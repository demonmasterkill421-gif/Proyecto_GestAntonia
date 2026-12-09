"""Poblamiento masivo (REN) — SOLO en una base de pruebas vacía, nunca en la del servidor.
Uso: CLAVE_PRUEBA=<clave para las cuentas ficticias> python pruebas_es3/rendimiento/poblar.py

: datos sintéticos realistas generados por IA para medir rendimiento.
4 locales, 24 especialistas, 6 recepcionistas, 35 servicios, ~45.000 ventas en 180 días y asistencia diaria."""
import os, random, sys, time
from datetime import timedelta, datetime, time as hora
from decimal import Decimal

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))  # raíz del proyecto
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "gestantonia.settings")
import django
django.setup()
from django.conf import settings
if not settings.DEBUG:
    sys.exit("Solo con DJANGO_DEBUG=True (base de desarrollo o de pruebas).")
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone
from asistencia.models import RegistroDeAsistencia
from catalogo.models import Servicio, Producto, Inventario
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import RegistroDeVenta, DetalleVenta

random.seed(2026)
t0 = time.time()
CLAVE = os.environ["CLAVE_PRUEBA"]
hash_ = make_password(CLAVE)
NOMBRES = ["Antonella","Carolina","Catalina","Constanza","Liz","Javiera","Fernanda","Valentina","Martina","Isidora",
           "Josefa","Florencia","Amanda","Trinidad","Agustina","Renata","Emilia","Paula","Daniela","Camila",
           "Sofía","Maite","Antonia","Rocío","Ignacia","Francisca","Bárbara","Macarena","Pía","Belén"]
APELLIDOS = ["Vargas","Miranda","Reyes","Pérez","Castro","Soto","Muñoz","Rojas","Díaz","Contreras","Silva","Morales"]
locales = [Local.objects.create(nombre=n, ubicacion="Calama") for n in
           ["Local Centro Espinosa", "Local Mall Plaza Calama", "Local Granaderos", "Local Villa Ayquina"]]
admin = Usuario.objects.create(username="admin@rend.test", email="admin@rend.test", password=hash_,
                               first_name="Antonia", rol=Usuario.Rol.ADMINISTRADOR, is_staff=True)
recep, trab, i = {}, {}, 0
for l in locales:
    recep[l.pk] = []
    for k in range(2 if l.pk == locales[0].pk else 1):
        i += 1
        recep[l.pk].append(Usuario.objects.create(username=f"recep{i}@rend.test", email=f"recep{i}@rend.test",
                                                  password=hash_, first_name=NOMBRES[-i], rol=Usuario.Rol.RECEPCIONISTA, local=l))
    trab[l.pk] = []
    for k in range(6):
        i += 1
        trab[l.pk].append(Usuario.objects.create(username=f"esp{i}@rend.test", email=f"esp{i}@rend.test",
                          password=hash_, first_name=NOMBRES[i % 30], last_name=random.choice(APELLIDOS),
                          rol=Usuario.Rol.TRABAJADOR, local=l, porcentaje_comision=random.choice([8, 10, 12, 15])))
TIPOS = [("Depilación de cejas", "DEPILACION", 8000), ("Depilación de rostro", "DEPILACION", 12000),
         ("Depilación de axilas", "DEPILACION", 10000), ("Depilación de bikini", "DEPILACION", 15000),
         ("Depilación de piernas completas", "DEPILACION", 24000), ("Manicura tradicional", "MANICURE", 12000),
         ("Manicura semipermanente", "MANICURE", 18000), ("Pedicura spa", "PEDICURE", 20000),
         ("Uñas acrílicas", "DISENO_UNAS", 28000), ("Diseño de uñas", "DISENO_UNAS", 6000),
         ("Lifting de pestañas", "LIFTING", 25000), ("Masaje relajante", "MASAJE", 30000),
         ("Masaje descontracturante", "MASAJE", 35000), ("Limpieza facial", "OTRO", 28000)]
servicios = [Servicio.objects.create(nombre=n, tipo=t, precio=p) for n, t, p in TIPOS]
for k in range(21):
    n, t, p = random.choice(TIPOS)
    servicios.append(Servicio.objects.create(nombre=f"{n} promo {k+1}", tipo=t, precio=int(p * 0.9)))
productos = [Producto.objects.create(nombre=f"Producto {k+1}", tipo="VENTA", precio=random.randint(3, 15) * 1000)
             for k in range(15)]
for p in productos:
    for l in locales:
        Inventario.objects.create(producto=p, local=l, cantidad=10**6)

hoy = timezone.localdate()
DIAS = 180
ventas, detalles, asist = [], [], []
folio = {l.pk: 0 for l in locales}
for d in range(DIAS, -1, -1):
    dia = hoy - timedelta(days=d)
    if dia.weekday() == 6:
        continue
    for l in locales:
        for _ in range(random.randint(55, 75)):
            folio[l.pk] += 1
            f = timezone.make_aware(datetime.combine(dia, hora(random.randint(10, 20), random.randint(0, 59))))
            anulada = random.random() < 0.02
            ventas.append(RegistroDeVenta(local=l, recepcionista=random.choice(recep[l.pk]), fecha=f,
                          metodo_pago=random.choice(["EFECTIVO", "DEBITO", "CREDITO", "TRANSF"]),
                          estado="ANULADA" if anulada else "CONFIRMADA", folio=folio[l.pk],
                          descuento=Decimal(random.choice([0, 0, 0, 5, 10]))))
        for t in trab[l.pk]:
            if random.random() < 0.9:
                e = timezone.make_aware(datetime.combine(dia, hora(10, random.randint(0, 15))))
                asist.append(RegistroDeAsistencia(trabajador=t, local=l, fecha=dia, hora_entrada=e,
                             inicio_colacion=e + timedelta(hours=4), fin_colacion=e + timedelta(hours=5),
                             hora_salida=e + timedelta(hours=9, minutes=random.randint(0, 40)), estado="COMPLETA"))
with transaction.atomic():
    RegistroDeVenta.objects.bulk_create(ventas, batch_size=5000)
    for v in ventas:
        base = 0
        for _ in range(random.choice([1, 1, 1, 2, 2, 3])):
            if random.random() < 0.85:
                s = random.choice(servicios)
                c, pu, tr = 1, s.precio, random.choice(trab[v.local_id])
                detalles.append(DetalleVenta(venta=v, item=s, cantidad=c, precio_unitario=pu, trabajador=tr,
                                             porcentaje_comision=tr.porcentaje_comision))
            else:
                p = random.choice(productos)
                c, pu = random.randint(1, 3), p.precio
                detalles.append(DetalleVenta(venta=v, item=p, cantidad=c, precio_unitario=pu))
            base += c * pu
        v.monto_base = base
        v.monto_total = int(round(base * (100 - float(v.descuento)) / 100))
    DetalleVenta.objects.bulk_create(detalles, batch_size=5000)
    RegistroDeVenta.objects.bulk_update(ventas, ["monto_base", "monto_total"], batch_size=5000)
    RegistroDeAsistencia.objects.bulk_create(asist, batch_size=5000)
print(f"Locales: {len(locales)} | Usuarios: {Usuario.objects.count()} | Servicios: {len(servicios)} | Productos: {len(productos)}")
print(f"Ventas: {len(ventas):,} | Líneas de venta: {len(detalles):,} | Registros de asistencia: {len(asist):,}".replace(",", "."))
print(f"Período: {hoy - timedelta(days=DIAS)} a {hoy} | Tiempo de carga: {time.time() - t0:.1f} s")
