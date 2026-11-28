# Photolog 📷

Galería de fotos privadas por usuario, hecha con **Django 6** y desplegada en **AWS**.
Subes fotos → se guardan en **Amazon S3** → una función **Lambda** crea la miniatura →
la base de datos vive en **Amazon RDS PostgreSQL** → la app corre en **Elastic Beanstalk**
→ los logs van a **CloudWatch**.

Es un proyecto pensado para **aprender AWS con algo real**: no es un "hola mundo",
tiene login, permisos, subida de archivos, almacenamiento de objetos, proceso asíncrono
y CI/CD.

```
 Navegador
    │  HTTPS
    ▼
 Elastic Beanstalk (EC2 + ALB)  ──►  RDS PostgreSQL
    │  gunicorn/Django                    (metadatos)
    │
    ├──► S3  photos/  (imagen original, bucket privado)
    │        │  evento ObjectCreated
    │        ▼
    │     Lambda (Pillow) ──► S3  thumbs/  (miniatura)
    │
    └──► CloudWatch Logs
```

## Servicios de AWS que practicas

| Servicio | Para qué se usa en este proyecto |
|---|---|
| **S3** | Guardar originales y miniaturas. Bucket privado + URLs firmadas. |
| **Lambda** | Generar miniaturas al vuelo cuando S3 recibe una foto. |
| **RDS (PostgreSQL)** | Base de datos de usuarios, álbumes y fotos. |
| **Elastic Beanstalk** | Desplegar Django con gunicorn, balanceador y logs. |
| **IAM** | Rol de instancia (sin claves en el código) y rol de Lambda. |
| **CloudWatch** | Logs de la app y de la función Lambda. |
| **Budgets** | Alarma de gasto para no llevarte sustos. |

## Arranque en local (sin AWS, 2 minutos)

Requisitos: Python 3.12+ (probado con 3.14) y Git.

```powershell
cd C:\Users\mrlui\Projects\photolog

# 1. Entorno virtual (ya está creado, pero por si acaso)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Dependencias
pip install -r requirements.txt

# 3. Configuración
Copy-Item .env.example .env

# 4. Base de datos y usuario admin
python manage.py migrate
python manage.py createsuperuser

# 5. Arranca
python manage.py runserver
```

Abre <http://127.0.0.1:8000>, crea una cuenta en **Crear cuenta**, crea un álbum y
sube fotos. Las miniaturas se generan en `media/thumbs/` automáticamente.

### Tests

```powershell
python manage.py test
```

Cubren: slugs únicos, permisos de álbumes públicos/privados, subida con generación de
miniatura, borrado de archivos y registro de usuarios.

## Estructura del proyecto

```
photolog/
├─ config/                 # settings, urls, wsgi
├─ gallery/                # la app: modelos, vistas, formularios, tests
│  ├─ models.py            # Album y Photo
│  ├─ thumbnails.py        # miniaturas en local (misma lógica que Lambda)
│  └─ management/commands/make_thumbs.py
├─ templates/              # plantillas (Tailwind por CDN)
├─ lambda/thumbnail/       # función Lambda que corre en AWS
├─ scripts/
│  ├─ build_lambda.ps1     # empaqueta Pillow para Linux
│  └─ deploy_lambda.ps1    # crea/actualiza la Lambda y el evento de S3
├─ .ebextensions/          # configuración de Elastic Beanstalk
├─ .github/workflows/      # tests + despliegue automático
├─ Procfile                # gunicorn
├─ requirements.txt
└─ PLAN.md                 # 👈 guía paso a paso de AWS
```

## Cómo se activa AWS

Todo se controla con variables de entorno (`.env` en local, `eb setenv` en AWS):

| Variable | Local | AWS |
|---|---|---|
| `USE_S3` | `False` | `True` |
| `AWS_STORAGE_BUCKET_NAME` | vacío | tu bucket |
| `DATABASE_URL` | vacío (SQLite) | `postgres://...` de RDS |
| `DJANGO_DEBUG` | `True` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `localhost` | dominio de EB |

El código es el mismo: si `USE_S3=True`, `django-storages` guarda en S3 y las URLs
pasan a ser firmadas. Si estás en una instancia EC2 con rol IAM, **no hay claves**
en el servidor: boto3 las pide al metadata service.

## Siguiente paso

Sigue **[PLAN.md](PLAN.md)**. Está dividido en pasos pequeños, con comandos listos
para copiar, y termina con la limpieza de recursos para que no te cobren de más.

> ⚠️ Práctica con una cuenta de laboratorio. No uses el usuario **root** para nada
> salvo crear tu usuario IAM y activar MFA. Configura una alarma de presupuesto
> antes de crear recursos.
