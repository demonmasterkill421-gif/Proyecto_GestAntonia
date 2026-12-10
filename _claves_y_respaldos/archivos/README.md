GestAntonia

1. Configuración de PostgreSQL

- Puerto: 5432 (el que propone el instalador).
- Base de datos: gestantonia
- Usuario: gestantonia (con permiso CREATEDB, necesario para correr las pruebas).

Crear el usuario y la base, entrando con el superusuario postgres:

    psql -U postgres

Luego, dentro de psql:

    CREATE USER gestantonia WITH PASSWORD 'una-clave-segura' CREATEDB;
    CREATE DATABASE gestantonia OWNER gestantonia ENCODING 'UTF8';
    \q

Si psql no se reconoce, agreguen C:\Program Files\PostgreSQL\18\bin a la variable Path y reabra la consola.

El proyecto lee la conexión desde el archivo .env (que no se sube a GitHub). Para crearlo:

    copy .env.example .env

Y completen estos valores:

    DB_NAME=gestantonia
    DB_USER=gestantonia
    DB_PASSWORD=La clave creada en en CREATE USER
    DB_HOST=localhost
    DB_PORT=5432
    DJANGO_SECRET_KEY=una clave aleatoria (que se genera con: python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")


2. Configuración de DBeaver

- Nueva conexión: Database > New Database Connection > PostgreSQL.
- Host: localhost / Port: 5432 / Database: gestantonia
- Usuario: gestantonia / Password: la misma del .env (marque Save password).
- Test Connection. La primera vez acepte descargar el driver.

Para ver el diagrama: Databases > gestantonia > Schemas > public > Tables, seleccione las tablas
del proyecto con Ctrl + clic y use clic derecho > View Diagram.

Para exportarlo: clic derecho sobre el fondo del diagrama > Save diagram as... y guárdelo en
docs\diagrama_bd_dbeaver.png. En docs\diagrama_bd_referencia.png hay uno de referencia para comparar.


3. Migraciones

Instalar dependencias y crear las tablas (con el entorno virtual activo):

    pip install -r requirements.txt
    python manage.py migrate
    python manage.py cargar_datos_demo
    python manage.py cargar_demo_reservas
    python manage.py test
    python manage.py runserver

- Las migraciones ya vienen en cada app (carpetas migrations). No hay que generarlas de nuevo.
- Use python manage.py makemigrations solo cuando cambie un models.py, y suba la migración nueva junto
  con ese cambio. Conviene que una sola persona a la vez modifique los modelos.
- settings.py define AUTH_USER_MODEL = "usuarios.Usuario". Debe estar antes del primer migrate; si alguien
  migró sin él, hay que borrar la base, crearla de nuevo y volver a ejecutar migrate.
- python manage.py test debe terminar con OK (cada módulo agrega sus propias pruebas).
- cargar_demo_reservas ejecuta primero cargar_datos_demo y agrega clientes y reservas de prueba (ver sección 7).
  Se puede repetir sin duplicar datos.


4. Detalles del programa

Aplicaciones y tablas (una app por bloque del diagrama de clases):

- usuarios: tabla usuarios_usuario. Administrador, Recepcionista y Trabajador son modelos proxy de
  Usuario (comparten la tabla y se distinguen por el campo rol). Se inicia sesión con el correo.
- locales: tabla locales_local.
- catalogo: tablas catalogo_item, catalogo_servicio, catalogo_producto y catalogo_inventario
  (stock de cada producto por local). Servicio y Producto heredan de Item.
- ventas: tablas ventas_registrodeventa y ventas_detalleventa (ítems de cada venta).
- asistencia: tablas asistencia_registrodeasistencia y asistencia_codigoqr.

Tablas que no estaban en el diagrama de clases: ventas_detalleventa, catalogo_inventario y
asistencia_codigoqr.

Funcionamiento:

- http://127.0.0.1:8000/ abre el inicio de sesión y redirige al panel de cada rol.
- http://127.0.0.1:8000/admin/ es el CRUD de locales, usuarios, catálogo, inventario, ventas y asistencia
  (solo administradora).
- La sesión se cierra sola tras 30 minutos sin actividad.
- Las contraseñas se guardan cifradas (hash PBKDF2).
- Al confirmar una venta se descuenta el stock del local y se asigna un folio de boleta correlativo
  por local. Una venta anulada devuelve el stock.
- La comisión de cada trabajadora se calcula sobre el monto total con su porcentaje de comisión.
- La asistencia se marca escaneando el QR del local: el primer escaneo del día es la entrada y el
  segundo la salida. La administradora puede corregir un marcaje indicando el motivo.

Usuarios de prueba (creados por cargar_datos_demo; el comando muestra la clave al terminar). Son solo para
desarrollo: en cualquier servidor publicado en internet hay que cambiarles la clave apenas se cargan (sección 8)
y borrarlos antes de entregar el sistema a la clienta.

- admin@gestantonia.cl - Administradora
- paola@gestantonia.cl - Recepcionista, Local Mall Plaza Calama
- fernanda@gestantonia.cl - Trabajadora, manicurista
- liz@gestantonia.cl - Trabajadora, depiladora

_______REACT______________________________________________________

5. Dependencias para trabajar con React

Backend (paquetes extra para que React se conecte con Django; deben estar en requirements.txt):

- djangorestframework
- djangorestframework-simplejwt
- django-cors-headers

Si falta alguno, instalarlo con:

    python -m pip install djangorestframework djangorestframework-simplejwt django-cors-headers

Frontend (carpeta frontend):

- Node.js 20.19 o superior (incluye npm).
- Paquetes: react, react-dom, react-router-dom, axios, lucide-react, tailwindcss, @tailwindcss/vite, vite y
  @vitejs/plugin-react. Las versiones exactas están en frontend/package.json, y se instalan todos juntos con:

    cd frontend
    npm install

- Tailwind es la versión 4: no se usa tailwind.config.js, postcss ni autoprefixer. No instalar Tailwind 3.
- Crear el archivo frontend/.env (no se sube a GitHub) con esta línea, dejándola vacía:

    VITE_API_URL=

- Para correr el frontend (con el backend corriendo en otra terminal):

    npm run dev



Testing_____________________________________________________________________

6. Compartir la aplicación para pruebas

Siempre deben estar corriendo las dos partes: el backend (python manage.py runserver) y el frontend (npm run dev).
Se comparte únicamente el puerto 5173 (el frontend). El puerto 8000 es Django y no se comparte.
Para que el login funcione desde otro computador, frontend/.env debe tener VITE_API_URL= vacío.

Opción A: puerto de prueba en Visual Studio Code (por internet)

- Abrir la pestaña Puertos (abajo, junto a la terminal).
- Reenviar el puerto 5173 (Forward a Port).
- Clic derecho sobre el 5173 > Port Visibility > Public.
- Copiar la dirección que termina en -5173 y enviarla.
- Al terminar, volver a poner el puerto en Private o detener el reenvío.
- Si la persona ve un error 403, el puerto sigue en Private.
- La cámara del QR solo funciona en páginas https, como la de este puerto.

Si Vite responde "Blocked request. This host is not allowed", agregar esto en frontend/vite.config.js, dentro de server:

    allowedHosts: true




Opción B: red local (mismo wifi) (PARA TELÉFONOS)

- Iniciar el frontend así:

    npm run dev -- --host

- Vite muestra una dirección parecida a http://192.168.x.x:5173. Abrirla en el otro computador o en el celular.
- Ambos dispositivos deben estar en la misma red wifi.
- Esta dirección es http, por lo que sirve para ver el diseño pero no para la cámara del QR.




Reservas_____________________________________________________________

7. Módulo de Reservas y Personal (Equipo 4)

Pantallas (Django, para recepcionista y administradora):

- http://127.0.0.1:8000/reservas/agenda/ : agenda del día por bloques de 30 minutos (ocupado o libre) por
  especialista. Para otra fecha: ?fecha=AAAA-MM-DD. Un bloque ocupado abre el detalle de la reserva.
- http://127.0.0.1:8000/reservas/nueva/ : nueva reserva. La hora de término se calcula con la duración del
  servicio y no permite topes; si hay uno, sugiere los horarios libres más cercanos.
- http://127.0.0.1:8000/reservas/clientes/buscar/ : buscar cliente por teléfono o registrarlo (exige su
  consentimiento, leyes 19.628 y 21.719).
- Detalle de la reserva: reprogramar (libera el bloque anterior) o cancelar con motivo (no se borra el registro).
- Especialistas por local (alta, edición y desactivación): solo la administradora, desde su panel.
- Cada recepcionista solo ve y agenda en su propio local.

Tablas nuevas (app reservas): reservas_cliente y reservas_reserva. Migraciones 0001 y 0002; solo hay
que ejecutar python manage.py migrate.

Cuentas extra que crea cargar_demo_reservas (misma clave de prueba que las anteriores):

- rocio@gestantonia.cl - Recepcionista, Local Centro 1
- camila@gestantonia.cl - Trabajadora, cosmetóloga

API REST para React (tarea 2.17). Prefijo /api/reservas/, con el token JWT de /api/login/
(encabezado Authorization: Bearer <token>). Recepcionista: solo su local. Administradora: todos, con ?local=<id>.

- GET  agenda/?fecha=AAAA-MM-DD : bloques de 30 min por especialista (LIBRE u OCUPADO con la reserva).
- GET y POST reservas/ : lista (?fecha=, ?especialista=, ?estado=, ?cliente=) y nueva. Si hay tope responde
  400 con "inicio" y "sugerencias" (horarios libres cercanos).
- GET reservas/<id>/ ; POST reservas/<id>/reprogramar/ {"inicio"} ; POST reservas/<id>/cancelar/ {"motivo"}.
- GET clientes/?telefono=... (búsqueda) ; POST clientes/ {"nombre", "telefono", "consentimiento": true}.
- GET servicios/ : servicios vigentes con su duración.
- GET locales/ : locales con id y nombre (para los selectores de React).
- especialistas/ : CRUD de la administradora (POST, PATCH, <id>/desactivar/, <id>/activar/); la
  recepcionista solo puede leer las activas de su local.

Pruebas: python manage.py test reservas -v 2 (106 pruebas del módulo: 69 de pantallas y 37 de la API).

Despliegue_____________________________________________________________

8. Despliegue en servidor (AWS Academy, Hostinger u otro VPS)

El proyecto se publica en un servidor Ubuntu 24.04 con deploy/deploy_gestantonia.sh. El script instala
PostgreSQL, Gunicorn, Nginx, Node.js y el build de React, escribe el .env del servidor con claves aleatorias y
pide un certificado HTTPS gratuito. La dirección queda como https://<ip-con-guiones>.sslip.io, salvo que se
indique un dominio propio.

Instalación (una sola vez, conectado al servidor por SSH):

    curl -fsSLO https://raw.githubusercontent.com/demonmasterkill421-gif/Proyecto_GestAntonia/main/deploy/deploy_gestantonia.sh
    sudo CERTBOT_EMAIL=correo@inacap.cl bash deploy_gestantonia.sh

Opciones (se escriben antes de bash):

- CARGAR_DEMO=si : carga los locales, cuentas, catálogo e inventario de prueba.
- BRANCH=nombre-rama : despliega otra rama en vez de main.
- DOMINIO=midominio.cl : usa un dominio propio que ya apunte a la IP del servidor.

Después de instalar:

    M="sudo -u gestantonia /opt/gestantonia/venv/bin/python /opt/gestantonia/app/manage.py"
    $M createsuperuser
    $M cargar_datos_demo
    $M changepassword admin@gestantonia.cl

- createsuperuser crea la cuenta técnica del equipo (no la de la clienta).
- Los datos de prueba ya no tienen una clave fija en el repositorio: cargar_datos_demo genera una al azar y la
  muestra al terminar (o usa CLAVE_DEMO del .env).

Cambiar de una vez TODAS las contraseñas (claves aleatorias que cumplen las reglas; cierra todas las sesiones):

    $M rotar_claves --salida /tmp/claves_nuevas.txt --confirmar

Las claves quedan solo en ese archivo (nunca en pantalla): entréguelas en persona y bórrelo. Sin --confirmar
muestra cuántas cuentas cambiaría; --excepto correo deja fuera una cuenta.

Respaldos de la base de datos (pantalla Respaldos del panel de la administradora):

- El servidor crea una copia cada 24 horas (timer gestantonia-respaldo, 03:15 hora de Chile; si estaba apagado,
  apenas enciende) en /opt/gestantonia/respaldos. Guarda 14 automáticas, 20 manuales y 5 «antes de restaurar».
- Desde la pantalla se crea una copia, se descarga o se vuelve a la última copia (pide la contraseña y escribir
  RESTAURAR). Antes de restaurar se guarda una copia del estado actual para poder deshacerlo.
- Por terminal: $M respaldar · $M restaurar_respaldo --listar · $M restaurar_respaldo [--archivo NOMBRE]
- En Windows, pg_dump y pg_restore se buscan solos en C:\Program Files\PostgreSQL; si no, DJANGO_PG_BIN en el .env.

Actualizar el servidor con lo último de main (después de aceptar el pull request):

    sudo bash deploy_gestantonia.sh

Descarga main, aplica las migraciones y recompila React. No borra la base de datos ni cambia las claves del .env.
Si el pull request modificó el propio script, primero hay que volver a descargarlo con el comando curl de arriba.

Reglas del servidor:

- Puertos abiertos: 22 (SSH, solo desde la IP de quien administra), 80 y 443. El 5432 de PostgreSQL nunca se
  abre a internet: DBeaver se conecta por un túnel SSH (pestaña SSH de la conexión).
- La contraseña de la base de datos está en /opt/gestantonia/app/.env (sudo grep DB_PASSWORD ...).
- Respaldo antes de cada presentación: sudo -u postgres pg_dump -Fc gestantonia > ~/respaldo_$(date +%F).dump
- Nunca subir a GitHub el .env, la llave .pem del servidor ni respaldos con datos reales.

Despliegue en Vercel: ya no se usa. Si vuelven a aparecer vercel.json o .vercelignore, se pueden borrar.

Unir ramas: siempre con pull request hacia main desde una rama creada a partir de main actualizado
(git switch main, git pull, git switch -c nombre-rama). No usar --allow-unrelated-histories: si GitHub dice que
las ramas no tienen historia en común, la rama se creó desde una copia aparte del proyecto.
