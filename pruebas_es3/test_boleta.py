"""PRUEBAS DE LA BOLETA COMO RECEPCIONISTA (segunda ronda ES3): control de acceso, asignación masiva,
textos enormes (DoS), cierre de sesión con tokens y contraseñas con palabras del negocio."""
import time

from rest_framework.test import APIClient

from ventas.models import RegistroDeVenta

from .base import CLAVE, BaseES3


class B01AsignacionMasiva(BaseES3):
    def test_b01_la_recepcionista_no_puede_forzar_local_estado_folio_ni_precio(self):
        """B-01 Asignación masiva: local, estado, folio, total, fecha y precio enviados a mano se ignoran"""
        r = self.como(self.recep).post("/api/ventas/", {
            "metodo_pago": "EFECTIVO", "local": self.centro.pk, "estado": "ANULADA", "folio": 999,
            "monto_total": 1, "fecha": "2020-01-01T00:00:00Z", "recepcionista": self.admin.pk,
            "detalles": [{"item": self.manicura.pk, "cantidad": 1, "trabajador": self.camila.pk,
                          "precio_unitario": 1, "porcentaje_comision": 99}]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        v = RegistroDeVenta.objects.get(pk=r.data["id"])
        self.assertEqual((v.local, v.estado, v.folio, v.monto_total, v.recepcionista), (self.mall, "CONFIRMADA", 1, 20000, self.recep))
        self.assertEqual(v.detalles.get().porcentaje_comision, 10)


class B02Idor(BaseES3):
    def test_b02_recorrer_ids_de_boletas_de_otro_local(self):
        """B-02 IDOR: la recepcionista del Centro recorre los ids de las boletas del Mall y recibe 404 en todas"""
        ids = [self.vender([{"item": self.manicura, "cantidad": 1}]).pk for _ in range(5)]
        api = self.como(self.recep_centro)
        self.assertEqual({api.get(f"/api/ventas/{i}/boleta/").status_code for i in ids}, {404})


class B03Descripcion(BaseES3):
    def test_b03_descripcion_limitada_y_boleta_rapida_con_textos_largos(self):
        """B-03 DoS: la descripción se limita a 200 caracteres y una venta antigua con 200.000 genera su boleta en < 3 s"""
        api = self.como(self.recep)
        base = {"metodo_pago": "EFECTIVO", "detalles": [{"item": self.manicura.pk, "cantidad": 1, "trabajador": self.camila.pk}]}
        self.assertEqual(api.post("/api/ventas/", {**base, "descripcion": "A" * 201}, format="json").status_code, 400)
        self.assertEqual(api.post("/api/ventas/", {**base, "descripcion": "A" * 200}, format="json").status_code, 201)
        vieja = self.vender([{"item": self.manicura, "cantidad": 1}])
        RegistroDeVenta.objects.filter(pk=vieja.pk).update(descripcion="A" * 200000)  # dato guardado antes del arreglo
        t0 = time.perf_counter()
        b = api.get(f"/api/ventas/{vieja.pk}/boleta/")
        self.assertEqual(b.status_code, 200)
        self.assertLess(time.perf_counter() - t0, 3)


class B04CierreDeSesion(BaseES3):
    def test_b04_logout_invalida_el_refresh_y_la_renovacion_lo_rota(self):
        """B-04 Sesión: cerrar sesión invalida el refresh y cada renovación deja inservible el refresh anterior"""
        c = APIClient()
        login = c.post("/api/login/", {"email": self.recep.email, "password": CLAVE}, format="json").data
        r1 = c.post("/api/token/refresh/", {"refresh": login["refresh"]}, format="json")
        self.assertEqual(r1.status_code, 200)
        self.assertIn("refresh", r1.data)  # rota: entrega uno nuevo
        self.assertEqual(c.post("/api/token/refresh/", {"refresh": login["refresh"]}, format="json").status_code, 401)
        self.assertEqual(c.post("/api/logout/", {"refresh": r1.data["refresh"]}, format="json").status_code, 205)
        self.assertEqual(c.post("/api/token/refresh/", {"refresh": r1.data["refresh"]}, format="json").status_code, 401)
        self.assertEqual(c.post("/api/logout/", {"refresh": "basura"}, format="json").status_code, 205)


class B05Contrasenas(BaseES3):
    def test_b05_claves_con_palabras_del_negocio_se_rechazan(self):
        """B-05 Contraseñas: «Calama2026!», «antonia2026» o «Estética#2026» se rechazan; una clave sin esas palabras se acepta"""
        api = self.como(self.admin)
        datos = {"nombre": "Nueva", "rol": "RECEP", "local": self.mall.pk}
        for i, clave in enumerate(["Calama2026!", "antonia2026", "Estética#2026", "MiManicura-77"]):
            r = api.post("/api/usuarios/", {**datos, "email": f"n{i}@es3.test", "clave": clave}, format="json")
            self.assertEqual(r.status_code, 400, clave)
        r = api.post("/api/usuarios/", {**datos, "email": "ok@es3.test", "clave": "Tortuga-Verde-4719"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
