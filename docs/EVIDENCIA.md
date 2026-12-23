# Evidencia de pruebas

Ejecutadas el 2026-12-23 en local (Windows, Python 3.12) contra PostgreSQL 16 y MongoDB 8 reales en Docker.

## Pruebas automáticas

```
$ python -m pytest
35 passed in 10.60s
```

| Archivo | Pruebas | Qué comprueba |
|---|---|---|
| `tests/test_orders.py` | 15 | CRUD, validaciones, stock, estados, filtros y consultas |
| `tests/test_tenancy.py` | 12 | Aislamiento entre empresas, permisos y login |
| `tests/test_audit.py` | 5 | Historial en MongoDB, su caída y estado del servicio |
| `tests/test_load_data.py` | 3 | Carga de `data.json` |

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
29 files already formatted
```

## Aplicación completa en Docker

Peticiones reales a `http://127.0.0.1:8001`, con los datos de ejemplo:

| Prueba | Resultado |
|---|---|
| Pedir órdenes sin token | 401 |
| Ana consulta el historial de su orden | 200, con los eventos de MongoDB |
| Carlos pide una orden de la empresa de Ana | 404 |
| Pedir 999 unidades | 409, "Stock insuficiente de MOU-001: quedan 38." |
| Crear una orden con MongoDB apagado | 201, y el evento queda en los logs |
| Pedir el historial con MongoDB apagado | 503 |
| Cargar los datos por segunda vez | 0 registros nuevos |
| Usuario dentro del contenedor | `uid=10001(app)`, sin privilegios de administrador |

## Kubernetes

Validado con kubeconform en modo estricto. Revisa el formato; no se desplegó en un clúster.

```
Summary: 6 resources found in 3 files - Valid: 6, Invalid: 0, Errors: 0, Skipped: 0
```
