# Decisiones técnicas

Cada una sigue la misma idea: qué necesitaba, qué descarté y cuándo cambiaría de opinión.

## Herramientas

| Elegí | Porque | Descarté | Cambiaría si |
|---|---|---|---|
| Django REST Framework | Trae validación, permisos y paginación | Django solo: habría que escribirlo a mano | - |
| PostgreSQL | Varias personas compran a la vez y necesito bloquear solo la fila del producto | SQLite: un solo escritor y un archivo local, no sirve con varias réplicas. MySQL: válido, pero sin seguridad por filas | El equipo ya operara MySQL |
| MongoDB | El historial crece siempre, debe conservarse y cada evento tiene datos distintos | Redis: todo debe caber en memoria; lo usaría como caché | No fuera requisito: a este tamaño, JSONB en PostgreSQL sería más simple |
| Gunicorn | Atiende varias peticiones a la vez | `runserver`: solo para desarrollo | Hubiera mucho código asíncrono |
| Ruff y pytest | Una herramienta de estilo en vez de tres; pruebas cortas | Flake8 + Black + isort; unittest | - |

## Multitenant: una columna `tenant` en cada tabla

- Un esquema por empresa repite cada migración en todas las empresas. Una base por empresa aísla más, pero es lo más caro de operar. La usaría si un cliente exigiera aislamiento físico.
- La empresa sale del usuario autenticado, nunca de un dato que envíe el cliente.
- El filtro está en un solo lugar (`tenants/api.py`). Un dato ajeno responde 404, para no revelar que existe.
- **Riesgo:** una consulta nueva que no use esa clase podría olvidar el filtro. Las pruebas de `tests/test_tenancy.py` cubren las rutas actuales; cada ruta nueva necesita la suya. La siguiente barrera sería la seguridad por filas de PostgreSQL.

## Stock y compras simultáneas

Al crear una orden se bloquean sus productos con `SELECT ... FOR UPDATE`. La segunda compra espera, ve el stock actualizado y recibe un 409. Los productos se bloquean siempre en el mismo orden, para que dos órdenes no se esperen mutuamente.

## Las órdenes no cambian de productos

Una vez creada, una orden no permite editar sus ítems: se cancela y se crea otra. Así el stock siempre cuadra, el historial es claro y el total se puede guardar. El precio se copia en la orden, porque el producto puede cambiar de precio después.

## Movimientos de inventario

Cada orden registra una salida de stock, y cada cancelación una entrada. Así se puede explicar por qué cambió el stock.

**Límite:** editar el stock a mano en un producto todavía no genera un movimiento.

## Consulta optimizada

- El listado de órdenes hace 4 consultas de datos, haya 1 orden o 20 en la página. Sin `prefetch_related` haría consultas extra por cada orden y producto (problema N+1). Una prueba lo comprueba.
- Hay un índice por empresa, estado y fecha, y otro por empresa y fecha.
- El resumen se calcula en la base con `GROUP BY`, sin traer las órdenes a Python.
- **Límite:** buscar por parte del nombre del cliente no usa índice. Con muchos datos agregaría uno de trigramas (`pg_trgm`).

## Dos bases, sin transacción compartida

El evento se escribe en MongoDB después de confirmar la transacción de PostgreSQL. Así nunca hay historial de una orden que no se guardó.

**Limitación conocida:** si MongoDB está caído, la orden se guarda y el evento queda solo en los logs. En producción usaría el patrón *outbox*: guardar el evento en PostgreSQL junto con la orden y que otro proceso lo envíe a MongoDB, con reintentos.

## Carga de datos

Es un comando de Django: valida cada registro, carga todo o nada y se puede repetir sin duplicar.

- **Las órdenes del archivo ya ocurrieron.** Se guardan con su fecha, estado y precios originales, sin pasar por las reglas de una compra nueva.
- **El stock del archivo se toma como el actual**, y las órdenes importadas no lo descuentan. Es una suposición: el archivo no lo aclara y sus movimientos de inventario solo cubren una parte de las órdenes.
- **La orden 1002 es contradictoria:** viene `confirmed`, pero su entrega está `delivered`. Se guarda como `delivered`, el comando muestra un aviso y el estado original queda en el historial.
- Una referencia a un producto, cliente u orden de otra empresa detiene la carga.

Descarté `loaddata` porque exige un formato propio, y una migración porque cargaría datos de ejemplo en producción.

## Docker

- Dos etapas sobre `python:3.12-slim`. Alpine es menor, pero puede dar problemas con algunas librerías de Python.
- La aplicación no corre como administrador.
- Las dependencias se instalan antes de copiar el código, para aprovechar la caché.
- Las migraciones corren una sola vez, en un servicio aparte de la API.
- Los secretos llegan por variables de entorno. Sin `SECRET_KEY`, la aplicación no arranca.

## Qué mejoraría con más tiempo

1. *Outbox*, para no perder eventos.
2. Seguridad por filas en PostgreSQL.
3. Tokens con vencimiento: los de DRF no caducan.
4. Límite de intentos de login compartido en Redis: hoy cada proceso lleva su propia cuenta.
5. Roles dentro de cada empresa, métricas y alertas.
