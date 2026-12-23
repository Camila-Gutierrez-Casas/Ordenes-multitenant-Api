# Operación

## Kubernetes

| Archivo | Contenido |
|---|---|
| `k8s/config.yaml` | Configuración y ejemplo de secretos |
| `k8s/migrate-job.yaml` | Migraciones, una vez por versión |
| `k8s/api.yaml` | Deployment, Service y escalado automático (HPA) |

- El **Deployment** mantiene funcionando las copias de la aplicación y las actualiza poco a poco.
- El **Service** les da una dirección fija y reparte el tráfico entre las que están listas.

Antes de usarlos hay que publicar la imagen y cambiar los valores `REEMPLAZAR`, `USUARIO` y `example`. PostgreSQL y MongoDB se asumen como servicios administrados, fuera del clúster.

```bash
kubectl apply -f k8s/config.yaml
kubectl apply -f k8s/migrate-job.yaml
kubectl wait --for=condition=complete job/ordenes-api-migrate --timeout=120s
kubectl apply -f k8s/api.yaml
kubectl rollout status deployment/ordenes-api
```

## Escalar horizontalmente

1. La API no guarda estado: el token y los datos están en las bases, así que cualquier copia atiende cualquier petición.
2. El HPA mantiene entre 2 y 10 copias y agrega más cuando la CPU supera el 70 % de lo reservado.
3. Después, el límite es PostgreSQL. Cada copia puede abrir hasta 8 conexiones (2 procesos por 4 hilos): 10 copias son 80, cerca del límite habitual de 100. Ahí agregaría PgBouncer y luego réplicas de lectura.
4. Los procesos lentos, como reportes o envíos, pasarían a una cola.

## Diagnóstico básico en Linux

Si la aplicación no responde, reviso de afuera hacia adentro:

| Pregunta | Comando |
|---|---|
| ¿Responde? | `curl -i http://localhost:8001/health/ready` |
| ¿El contenedor está vivo? | `docker compose ps` |
| ¿Qué error da? | `docker compose logs --tail 100 api` |
| ¿Alguien escucha en el puerto? | `ss -tlnp` |
| ¿Hay CPU y memoria? | `top`, `free -h`, `docker stats` |
| ¿Hay disco? | `df -h`, `du -sh /var/*` |
| ¿Se quedó sin memoria? | `dmesg -T`, buscando "oom" |
| ¿Falló un servicio del sistema? | `systemctl status docker`, `journalctl -u docker -n 100` |

En Kubernetes: `kubectl get pods`, `kubectl describe pod <pod>`, `kubectl logs <pod> --previous`.
