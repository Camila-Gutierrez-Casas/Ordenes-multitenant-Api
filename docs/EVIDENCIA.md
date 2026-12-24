# Evidencia de pruebas

Ejecutadas el 2026-12-23 en local (Windows, Python 3.12) contra PostgreSQL 16 y MongoDB 8 reales en Docker.

## Pruebas automáticas

```
$ python -m pytest
41 passed in 12.85s
```

| Archivo | Pruebas | Qué comprueba |
|---|---|---|
| `tests/test_orders.py` | 15 | CRUD, validaciones, stock, estados, filtros y consultas |
| `tests/test_tenancy.py` | 15 | Aislamiento entre empresas, permisos y login |
| `tests/test_audit.py` | 5 | Historial en MongoDB, su caída y estado del servicio |
| `tests/test_load_data.py` | 5 | Carga de `data.json` y rechazo de datos dañados |
| `tests/test_migrations.py` | 1 | Las órdenes existentes no se pierden al cambiar las tablas |

Las más importantes:

- `test_two_buyers_cannot_take_the_last_unit`: dos compras simultáneas de la última unidad; solo una gana.
- `test_other_tenant_*`: una empresa no puede ver ni modificar datos de otra.
- `test_order_is_saved_when_mongo_is_down`: sin MongoDB, la orden se guarda.
- `test_order_list_uses_constant_queries`: las consultas no aumentan con el número de órdenes.

## Estilo

```
$ ruff check .
All checks passed!
$ ruff format --check .
31 files already formatted
```

## Aplicación completa en Docker

Carga de `data.json`:

```
Aviso: la orden 1002 venía 'confirmed', pero su entrega está 'delivered'; se guarda como 'delivered'.
Creados: 3 empresas, 3 usuarios, 9 productos, 5 clientes, 5 órdenes, 5 entregas, 4 movimientos.
```

Peticiones reales a `http://127.0.0.1:8001`:

| Prueba | Resultado |
|---|---|
| Pedir órdenes sin token | 401 |
| `tenant_a` consulta el historial de su orden | 200, con los eventos de MongoDB |
| `tenant_b` pide esa misma orden | 404 |
| Pedir 999 unidades (*) | 409, "Stock insuficiente" |
| Crear una orden con MongoDB apagado (*) | 201, y el evento queda en los logs |
| Pedir el historial con MongoDB apagado (*) | 503 |
| Cargar los datos por segunda vez | 0 registros nuevos |
| Usuario dentro del contenedor (*) | `uid=10001(app)`, sin privilegios de administrador |

(*) Hecho a mano en la primera versión, con datos de prueba anteriores. Los tres primeros casos también los cubren las pruebas automáticas.

## Kubernetes

Validado con kubeconform en modo estricto. Revisa el formato; no se desplegó en un clúster.

```
Summary: 6 resources found in 3 files - Valid: 6, Invalid: 0, Errors: 0, Skipped: 0
```
