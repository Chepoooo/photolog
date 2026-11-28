# Plan de práctica en AWS 🚀

Guía para llevar **Photolog** de tu PC a AWS, paso a paso. Cada paso deja algo
funcionando: no hace falta hacerlo todo el mismo día.

> Tiempo estimado: 2–4 horas repartidas. Coste si **no** tienes free tier: ~25 USD/mes.
> Con free tier (cuenta nueva) debería quedarse cerca de 0 durante los primeros meses.

---

## Paso 0 · Seguridad y presupuesto (15 min)

Estás usando **root**. Root solo sirve para tres cosas: activar MFA, crear tu usuario
IAM y configurar el presupuesto. Todo lo demás, con un usuario IAM.

- [ ] **MFA en root**: consola → menú de tu cuenta (arriba derecha) → *Security credentials*
      → *Assign MFA device*.
- [ ] **Alarma de presupuesto**: consola → *Billing and Cost Management* → *Budgets*
      → *Create budget* → *Zero-spend budget* o presupuesto mensual de **5 USD**
      con alerta a tu email al 80 %.
- [ ] **Usuario IAM**: *IAM* → *Users* → *Create user* → nombre `photolog-dev`
      → **sin** acceso a consola (solo CLI).
- [ ] Crea un grupo `photolog-devs` y añade estas políticas gestionadas:
      `AmazonS3FullAccess`, `AmazonRDSFullAccess`, `AWSElasticBeanstalkFullAccess`,
      `AWSLambda_FullAccess`, `CloudWatchLogsFullAccess`, `IAMFullAccess`.
      (Son amplias a propósito para el laboratorio. En producción se ajusta al mínimo.)
- [ ] En el usuario: *Security credentials* → *Create access key* → **Command Line Interface**
      → guarda la clave y el secreto.
- [ ] Configura el perfil local:

```powershell
aws configure --profile photolog
# AWS Access Key ID:     AKIA...
# AWS Secret Access Key: ...
# Default region name:   us-east-1
# Default output format: json

aws sts get-caller-identity --profile photolog
```

Anota el **Account ID** que devuelve el último comando: lo usarás en ARNs.

> 💡 `AWS_PROFILE=photolog` ya está en `.env`, así que la app usará ese perfil.

---

## Paso 1 · Que funcione en local (10 min)

```powershell
cd C:\Users\mrlui\Projects\photolog
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

- [ ] Abre <http://127.0.0.1:8000>, crea una cuenta, un álbum y sube 2–3 fotos.
- [ ] Comprueba que aparecen en `media/` y `media/thumbs/`.
- [ ] `python manage.py test` en verde.

---

## Paso 2 · Amazon S3 (20 min)

### 2.1 Crear el bucket

Consola → **S3** → *Create bucket*:

| Opción | Valor |
|---|---|
| Nombre | `photolog-fotos-TUINICIALES-2026` (único en todo el mundo) |
| Región | `us-east-1` |
| Block Public Access | **activado** (todo bloqueado) |
| Bucket Versioning | Disable (o Enable si quieres practicar) |
| Default encryption | SSE-S3 |

No hace falta política de bucket: la app accede con las credenciales IAM y genera
**URLs firmadas** (caducan en 1 hora).

### 2.2 Probar S3 desde tu PC

Edita `.env`:

```env
USE_S3=True
AWS_STORAGE_BUCKET_NAME=photolog-fotos-TUINICIALES-2026
AWS_S3_REGION_NAME=us-east-1
```

Reinicia `runserver`, sube una foto y compruébalo:

```powershell
aws s3 ls s3://photolog-fotos-TUINICIALES-2026/photos/ --profile photolog
aws s3 ls s3://photolog-fotos-TUINICIALES-2026/thumbs/photos/ --profile photolog
```

- [ ] Hay un objeto en `photos/`.
- [ ] `thumbs/` está vacío: **todavía no existe Lambda**, así que la web muestra la
      imagen original como respaldo (es el `onerror` de la plantilla).

> 🔍 Abre la URL de una imagen en el navegador: verás `?X-Amz-Signature=...`.
> Eso es una URL firmada. Si la recargas después de 1 hora, da 403. Es normal.

---

## Paso 3 · Elastic Beanstalk (30 min)

La CLI ya está instalada (`eb --version`).

```powershell
cd C:\Users\mrlui\Projects\photolog

# Inicializa la aplicación (elige la plataforma Python 3.13, SSH: No por ahora)
eb init photolog --platform python-3.13 --region us-east-1

# Genera una SECRET_KEY aleatoria
python -c "import secrets; print(secrets.token_urlsafe(50))"

# Crea el entorno (una sola instancia, lo más barato)
eb create photolog-env --single --instance-type t3.micro --envvars "DJANGO_SECRET_KEY=LA_CLAVE_ANTERIOR,DJANGO_DEBUG=False,DJANGO_ALLOWED_HOSTS=*"
```

- [ ] `eb status` muestra `Health: Green`.
- [ ] `eb open` abre la web pública. Regístrate y sube una foto.

Qué acaba de pasar: EB creó una EC2, instaló tus `requirements.txt`, ejecutó
`.ebextensions/01_django.config` (migraciones + collectstatic) y arrancó **gunicorn**
con el `Procfile`. Los logs ya están en CloudWatch:

```powershell
eb logs --cloudwatch
```

> ⚠️ Ahora mismo la base de datos es SQLite **dentro de la instancia**: si EB
> reemplaza la instancia, pierdes los datos. Eso lo arregla el paso 4.

---

## Paso 4 · RDS PostgreSQL (30 min + 10 de espera)

### 4.1 Crear la base de datos

Consola → **RDS** → *Create database*:

| Opción | Valor |
|---|---|
| Creation method | Standard create |
| Engine | PostgreSQL (última versión 17.x) |
| Templates | **Free tier** |
| DB instance identifier | `photolog-db` |
| Master username | `photolog` |
| Password | solo letras y números (evita `@ : / ?`) |
| Instance class | `db.t4g.micro` |
| Storage | 20 GiB gp2, autoscaling **off** |
| Multi-AZ | No |
| VPC | la **misma** que usa EB (por defecto: default VPC) |
| Public access | **No** |
| VPC security group | *Create new* → `photolog-rds-sg` |
| Initial database name | `photolog` |
| Backup retention | 0 días (laboratorio) |

### 4.2 Abrir el puerto solo a Elastic Beanstalk

1. Consola → **EC2** → *Security groups* → busca el grupo de EB
   (nombre tipo `awseb-e-...-stack-AWSEBSecurityGroup-...`). Copia su **Group ID**.
2. **RDS** → `photolog-db` → pestaña *Connectivity & security* → tu SG
   `photolog-rds-sg`.
3. *Inbound rules* → *Edit* → añade: **PostgreSQL (5432)**, origen = el **Security
   Group de EB** (no una IP).

### 4.3 Conectar la app

Copia el **Endpoint** de RDS y ejecuta (una sola línea):

```powershell
eb setenv DATABASE_URL="postgres://photolog:TU_PASSWORD@photolog-db.xxxxxxx.us-east-1.rds.amazonaws.com:5432/photolog"
eb deploy
```

- [ ] `eb deploy` termina en verde (las migraciones corren solas).
- [ ] Abre `https://TU-DOMINIO.elasticbeanstalk.com/health/db/` → `{"status": "ok"}`.
- [ ] Crea un superusuario para `/admin`:

```powershell
eb ssh
# dentro de la instancia:
source /var/app/venv/*/bin/activate
cd /var/app/current
python manage.py createsuperuser
exit
```

> Si `eb ssh` falla, ejecuta `eb ssh --setup` (crea un keypair). También puedes
> saltarte el admin: la app funciona sin él.

---

## Paso 5 · Lambda para las miniaturas (30 min)

### 5.1 Rol IAM para la función

1. **IAM** → *Roles* → *Create role* → *AWS service* → **Lambda** → siguiente.
2. Añade la política `AWSLambdaBasicExecutionRole` (logs en CloudWatch).
3. Nombre: `photolog-lambda-role`.
4. Créalo y añade una **política inline** (`photolog-s3-thumbs`) con este JSON
   (cambia `TU_BUCKET`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::TU_BUCKET/photos/*"
    },
    {
      "Effect": "Allow",
      "Action": "s3:PutObject",
      "Resource": "arn:aws:s3:::TU_BUCKET/thumbs/*"
    }
  ]
}
```

### 5.2 Desplegar código y conectar S3

```powershell
# Si PowerShell bloquea scripts:
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_lambda.ps1 `
  -BucketName TU_BUCKET `
  -RoleArn arn:aws:iam::TU_ACCOUNT_ID:role/photolog-lambda-role
```

El script: empaqueta Pillow para Linux (`build_lambda.ps1`), crea la función
`photolog-thumbnail` (Python 3.13, 512 MB), le da permiso a S3 y configura el evento
`ObjectCreated` con prefijo `photos/`.

- [ ] `aws s3 ls s3://TU_BUCKET/thumbs/photos/ --profile photolog` muestra archivos
      después de subir una foto nueva.
- [ ] En la web, la miniatura aparece en 1–3 segundos.
- [ ] Logs en vivo: `aws logs tail /aws/lambda/photolog-thumbnail --follow --profile photolog`.

> Las fotos subidas **antes** de crear Lambda no tienen miniatura. La web usa el
> original como respaldo; sube fotos nuevas para probar.

---

## Paso 6 · GitHub y despliegue automático (20 min)

```powershell
gh auth login

git init -b main
git add .
git commit -m "Photolog: galería Django con S3, RDS, Lambda y Elastic Beanstalk"
gh repo create photolog --public --source=. --remote=origin --push
```

Crea un usuario IAM solo para CI (`photolog-ci`, acceso por CLI) con
`AWSElasticBeanstalkFullAccess` y `AmazonS3FullAccess`, y guarda sus claves como
secretos del repo:

```powershell
gh secret set AWS_ACCESS_KEY_ID
gh secret set AWS_SECRET_ACCESS_KEY
gh secret set AWS_REGION --body "us-east-1"
gh secret set EB_APPLICATION_NAME --body "photolog"
gh secret set EB_ENVIRONMENT_NAME --body "photolog-env"
```

Cada `push` a `main` ejecuta los tests y, si has activado el despliegue, publica en EB.

- [ ] `gh variable set DEPLOY_ENABLED --body "true"` (después de guardar los secretos;
      sin esto el workflow solo ejecuta los tests).
- [ ] Haz un cambio pequeño, `git commit` + `git push`, y mira la pestaña **Actions**.

> 🔐 Mejora profesional: sustituir las claves por **OIDC** (GitHub se autentica con
> un rol IAM temporal). Búscalo como "GitHub Actions OIDC AWS" cuando lo domines.

---

## Paso 7 · Extras para lucirte (opcional)

- **HTTPS + dominio propio**: pide un certificado en **ACM**, crea un registro en
  **Route 53**, añade el listener 443 en el balanceador y activa
  `DJANGO_SECURE_SSL_REDIRECT=True`, `DJANGO_COOKIE_SECURE=True`,
  `DJANGO_CSRF_TRUSTED_ORIGINS=https://tudominio.com`.
- **CloudFront delante de S3**: con *Origin Access Control*, bucket privado y
  `AWS_S3_CUSTOM_DOMAIN` en la app. Ojo: al usar CloudFront, las URLs dejan de ir
  firmadas (`querystring_auth=False`), así que los objetos deben servirse por la CDN.
- **Alarma CloudWatch** de errores 5xx del balanceador.
- **Etiquetas de coste** (`Project=photolog`) en todos los recursos + activar
  *Cost allocation tags*.

---

## Paso 8 · Limpieza (¡importante!)

Cuando termines la práctica, borra todo para no pagar:

```powershell
eb terminate photolog-env --all

aws rds delete-db-instance --db-instance-identifier photolog-db `
  --skip-final-snapshot --delete-automated-backups --profile photolog

aws lambda delete-function --function-name photolog-thumbnail --profile photolog

aws s3 rm s3://TU_BUCKET --recursive --profile photolog
aws s3 rb s3://TU_BUCKET --profile photolog
```

Revisa **Billing → Cost Explorer** al día siguiente: debe quedar cerca de 0.

| Recurso | Coste aproximado (sin free tier) |
|---|---|
| EC2 t3.micro + ALB (single instance) | ~8–10 USD/mes |
| RDS db.t4g.micro + 20 GB | ~13–15 USD/mes |
| S3 (1 GB + 10k peticiones) | < 0,10 USD/mes |
| Lambda (1M invocaciones gratis) | 0 USD |
| CloudWatch Logs | céntimos |

---

## Problemas típicos

| Síntoma | Causa probable |
|---|---|
| `502 Bad Gateway` en EB | Mira `eb logs`. Suele ser `DATABASE_URL` mal escrita o falta `gunicorn`. |
| `DisallowedHost` | `DJANGO_ALLOWED_HOSTS` no incluye el dominio de EB. |
| `CSRF verification failed` | Falta `DJANGO_CSRF_TRUSTED_ORIGINS` con `https://...`. |
| `connection timed out` a RDS | Security group sin la regla 5432 desde el SG de EB, o RDS en otra VPC. |
| La miniatura no aparece | Lambda sin permiso `s3:PutObject`, notificación sin prefijo `photos/`, o mira sus logs. |
| URL de S3 da `403` | URL firmada caducada, objeto borrado, o el rol IAM no tiene `s3:GetObject`. |
| `eb deploy` falla en `migrate` | La instancia no llega a RDS (revisa el paso 4.2). |
| Estilos del admin sin CSS | `collectstatic` falló: revisa los logs del deploy. |

## Chuleta de comandos

```powershell
eb status                 # salud del entorno
eb logs --cloudwatch      # logs de la app
eb deploy                 # desplegar cambios
eb setenv VAR=valor       # variables de entorno
eb ssh                    # entrar a la instancia
eb terminate --all        # borrar entorno

aws s3 ls s3://BUCKET/photos/ --profile photolog
aws logs tail /aws/lambda/photolog-thumbnail --follow --profile photolog
aws rds describe-db-instances --query "DBInstances[].Endpoint.Address" --profile photolog
python manage.py test
```
