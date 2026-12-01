"""Formato del teléfono de la clienta al registrarla o corregirla (Edson).

Antes solo se revisaba que no estuviera vacío ni pasara de 15 caracteres, así que «+569999» se aceptaba.
"""
from django.test import SimpleTestCase
from rest_framework import status

from reservas.models import Cliente
from reservas.serializers import telefono_con_formato_valido, telefono_tiene_caracteres_invalidos

from .test_api import API, BaseAPI


class FormatoTelefonoTests(SimpleTestCase):
    def test_acepta_numeros_chilenos_en_sus_formas_habituales(self):
        for telefono in ["912345678", "56912345678", "+56912345678", "+56552345678", "552345678"]:
            with self.subTest(telefono=telefono):
                self.assertTrue(telefono_con_formato_valido(telefono))

    def test_rechaza_numeros_chilenos_incompletos_o_mal_escritos(self):
        for telefono in ["+569999", "569999", "9999", "91234567", "9123456789", "+5691234567", "012345678",
                         "+56012345678"]:
            with self.subTest(telefono=telefono):
                self.assertFalse(telefono_con_formato_valido(telefono))

    def test_detecta_letras_y_simbolos_que_no_son_de_un_telefono(self):
        for telefono in ["+56991809a", "9 1234 567a8", "abc", "+56 9 1234*5678", "56+912345678"]:
            with self.subTest(telefono=telefono):
                self.assertTrue(telefono_tiene_caracteres_invalidos(telefono))
        for telefono in ["+56 9 1234 5678", "9-1234-5678", "(55) 234 5678", " 912345678 "]:
            with self.subTest(telefono=telefono):
                self.assertFalse(telefono_tiene_caracteres_invalidos(telefono))

    def test_acepta_extranjeros_con_mas_y_codigo_de_pais(self):
        self.assertTrue(telefono_con_formato_valido("+59171234567"))      # Bolivia
        self.assertFalse(telefono_con_formato_valido("+5917"))            # demasiado corto


class TelefonoEnLaAPITests(BaseAPI):
    def registrar(self, telefono):
        return self.client.post(API + "clientes/", {"nombre": "Ana", "telefono": telefono, "consentimiento": True},
                                format="json")

    def test_no_registra_un_telefono_incompleto(self):
        self.como(self.paola)
        r = self.registrar("+569999")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("9 dígitos", str(r.data["telefono"]))
        self.assertFalse(Cliente.objects.filter(nombre="Ana").exists())

    def test_registra_un_celular_chileno_escrito_con_espacios(self):
        self.como(self.paola)
        r = self.registrar("+56 9 1234 5678")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["telefono"], "+56912345678")

    def test_avisa_si_el_telefono_trae_letras_en_vez_de_borrarlas(self):
        self.como(self.paola)
        r = self.registrar("+56 9 1234 567a8")          # sin el aviso quedaría guardado como +56912345678
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("solo puede tener números", str(r.data["telefono"]))
        r = self.client.patch(f"{API}clientes/{self.maria.pk}/", {"telefono": "+56991809a"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("solo puede tener números", str(r.data["telefono"]))

    def test_la_busqueda_tambien_avisa_si_hay_letras(self):
        self.como(self.paola)
        r = self.client.get(API + "clientes/", {"telefono": "9876a4321"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r.data["telefono"], ["El teléfono solo puede tener números (además de espacios, guiones y un + al inicio)."])

    def test_no_permite_corregir_a_un_telefono_incompleto(self):
        self.como(self.paola)
        r = self.client.patch(f"{API}clientes/{self.maria.pk}/", {"telefono": "9999"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("telefono", r.data)
