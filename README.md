# API de órdenes multitenant

API donde varias empresas gestionan productos, órdenes de compra y entregas sin ver los datos de las demás. Las órdenes viven en PostgreSQL y su historial de eventos en MongoDB.

**Stack:** Django REST Framework, PostgreSQL 16, MongoDB 8, Docker, GitHub Actions y Kubernetes.

- [Decisiones técnicas](docs/DECISIONES.md)
- [Operación: Kubernetes, escalado y diagnóstico en Linux](docs/OPERACIONES.md)
- [Evidencia de pruebas](docs/EVIDENCIA.md)

## Ejecutar

Solo necesitas Docker.

```bash
cp env.example .env
docker compose up --build
```

Esto levanta las bases, aplica las migraciones, carga `data/data.json` y publica la API en `http://localhost:8001`.

Usuarios de ejemplo: `ana` (Comercial Andina) y `carlos` (Distribuidora Caribe). Su contraseña es el valor de `DEMO_PASSWORD` en `.env`.

## Usar

```bash
# 1. Pedir el token
curl http://localhost:8001/api/v1/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "ana", "password": "<DEMO_PASSWORD>"}'

# 2. Usarlo en cada petición
curl http://localhost:8001/api/v1/orders/ -H "Authorization: Token <token>"
```

Todas las rutas empiezan por `/api/v1`.

| Ruta | Qué hace |
|---|---|
| `/products/`, `/orders/`, `/deliveries/` | CRUD completo: `GET`, `POST`, `PUT`, `PATCH`, `DELETE` |
| `POST /orders/{id}/confirm/` y `/cancel/` | Cambian el estado de la orden. Cancelar devuelve el stock. |
| `POST /deliveries/{id}/ship/` y `/complete/` | Avanzan la entrega y también su orden |
| `GET /orders/summary/` | Cantidad y valor por estado |
| `GET /orders/{id}/history/` | Une la orden (PostgreSQL) con sus eventos (MongoDB) |

Filtros de órdenes, combinables: `status`, `number`, `customer`, `created_from`, `created_to`, `min_total`, `max_total`, `sku`.

```
/api/v1/orders/?status=confirmed&customer=papeler&min_total=200000
```

Ejemplo para crear una orden:

```json
{
  "number": "OC-2001",
  "customer_name": "Cliente",
  "customer_email": "cliente@correo.example",
  "items": [{"product": 1, "quantity": 2}]
}
```

Estado del servicio: `/health/live` (el proceso responde) y `/health/ready` (puede recibir tráfico).

## Cargar datos

```bash
docker compose run --rm setup python manage.py load_data             # data/data.json
docker compose run --rm -v ./otro.json:/tmp/d.json setup python manage.py load_data /tmp/d.json
```

El `data.json` incluido es un ejemplo propio. Se carga todo o nada, y repetir el comando no duplica ni sobrescribe datos.

## Pruebas

Necesitas Python 3.12 o superior y las bases levantadas.

```bash
docker compose up -d --wait db mongo
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements-dev.txt
python -m pytest
ruff check .
```

## Estructura

```
config/    configuración y rutas
tenants/   empresas, usuarios y aislamiento entre empresas
orders/    productos, órdenes y entregas (services.py: reglas; audit.py: MongoDB)
tests/     pruebas
k8s/       manifiestos de Kubernetes
```
