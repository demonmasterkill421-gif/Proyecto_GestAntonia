import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { QRCodeSVG } from "qrcode.react";
import { ShieldCheck, ShieldOff, ShieldAlert, KeyRound, Copy } from "lucide-react";

import { Sidebar } from "../../../components/Sidebar";
import { Boton } from "../../../components/Boton";
import { useTitulo } from "../../../hooks/useTitulo";
import { activarMfa, configurarMfa, desactivarMfa, estadoMfa } from "../../../api/mfa.api";

const mensajeError = (err) => {
  const d = err?.response?.data;
  if (!d) return "No hay conexión con el servidor.";
  if (typeof d === "string") return `El servidor no respondió correctamente (error ${err.response.status}).`;
  return d.detail ?? "Ocurrió un error.";
};

export function SeguridadMfa() {
  useTitulo("Seguridad");

  const [cargando, setCargando] = useState(true);
  const [activado, setActivado] = useState(false);
  const [restantes, setRestantes] = useState(0);

  const [alta, setAlta] = useState(null); // { secreto, uri } durante el enrolamiento
  const [codigo, setCodigo] = useState("");
  const [procesando, setProcesando] = useState(false);
  const [codigosRespaldo, setCodigosRespaldo] = useState(null); // se muestran una sola vez
  const [codigoBaja, setCodigoBaja] = useState("");

  const cargar = async () => {
    setCargando(true);
    try {
      const { data } = await estadoMfa();
      setActivado(data.activado);
      setRestantes(data.codigos_respaldo_restantes);
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    cargar();
  }, []);

  const onConfigurar = async () => {
    setProcesando(true);
    try {
      const { data } = await configurarMfa();
      setAlta(data);
      setCodigo("");
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setProcesando(false);
    }
  };

  const onActivar = async () => {
    setProcesando(true);
    try {
      const { data } = await activarMfa(codigo.trim());
      setCodigosRespaldo(data.codigos_respaldo);
      setAlta(null);
      setActivado(true);
      toast.success("Verificación en dos pasos activada.");
      cargar();
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setProcesando(false);
    }
  };

  const onDesactivar = async () => {
    setProcesando(true);
    try {
      await desactivarMfa(codigoBaja.trim());
      setActivado(false);
      setCodigoBaja("");
      setCodigosRespaldo(null);
      toast.success("Verificación en dos pasos desactivada.");
      cargar();
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setProcesando(false);
    }
  };

  const copiar = (texto) => {
    navigator.clipboard?.writeText(texto).then(
      () => toast.success("Copiado."),
      () => {},
    );
  };

  return (
    <Sidebar fondo="bg-[#f1cfe4]">
      <div className="mx-auto max-w-3xl">
        <header className="mt-2 flex items-center gap-3">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#d61f9a] to-[#a8238f] text-white shadow-md">
            <ShieldCheck className="h-6 w-6" />
          </span>
          <div>
            <h1 className="text-2xl font-bold text-[#1f1218] sm:text-3xl">Seguridad</h1>
            <p className="text-sm text-[#6b4a5e] sm:text-base">
              Verificación en dos pasos para el inicio de sesión.
            </p>
          </div>
        </header>

        {cargando ? (
          <p className="mt-10 text-center text-gray-500">Cargando…</p>
        ) : (
          <div className="mt-6 rounded-3xl border border-[#e6b8d4] bg-white p-6 shadow-sm">
            {/* Estado */}
            <div className="flex items-center gap-3">
              {activado ? (
                <>
                  <ShieldCheck className="h-6 w-6 text-emerald-600" />
                  <div>
                    <p className="font-bold text-emerald-700">Activada</p>
                    <p className="text-sm text-gray-600">
                      Te quedan {restantes} código(s) de respaldo sin usar.
                    </p>
                  </div>
                </>
              ) : (
                <>
                  <ShieldOff className="h-6 w-6 text-gray-400" />
                  <div>
                    <p className="font-bold text-gray-700">Desactivada</p>
                    <p className="text-sm text-gray-600">
                      Agrega un segundo factor con tu app de autenticación (Google Authenticator, Authy…).
                    </p>
                  </div>
                </>
              )}
            </div>

            {/* Códigos de respaldo recién generados (se muestran una sola vez) */}
            {codigosRespaldo && (
              <div className="mt-5 rounded-2xl border border-amber-300 bg-amber-50 p-4">
                <div className="flex items-center gap-2 text-amber-800">
                  <KeyRound className="h-5 w-5" />
                  <p className="font-bold">Guarda tus códigos de respaldo</p>
                </div>
                <p className="mt-1 text-sm text-amber-800/90">
                  Sirven para entrar si pierdes el teléfono. Cada uno se usa una sola vez.
                  <strong> No se volverán a mostrar.</strong>
                </p>
                <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-sm">
                  {codigosRespaldo.map((c) => (
                    <span key={c} className="rounded bg-white px-3 py-1.5 text-center text-amber-900 shadow-sm">
                      {c}
                    </span>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => copiar(codigosRespaldo.join("\n"))}
                  className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-amber-800 hover:underline"
                >
                  <Copy className="h-4 w-4" /> Copiar todos
                </button>
              </div>
            )}

            {/* Enrolamiento (paso del QR) */}
            {!activado && alta && (
              <div className="mt-6 border-t border-[#f0dced] pt-6">
                <h2 className="text-lg font-bold text-[#1f1218]">1 · Escanea el código</h2>
                <p className="mt-1 text-sm text-gray-600">
                  Abre tu app de autenticación y escanea este QR (o ingresa la clave a mano).
                </p>
                <div className="mt-4 flex flex-col items-center gap-3 sm:flex-row sm:items-start">
                  <div className="rounded-2xl border border-gray-200 bg-white p-3">
                    <QRCodeSVG value={alta.uri} size={168} />
                  </div>
                  <div className="text-sm">
                    <p className="text-gray-600">Clave manual:</p>
                    <code className="mt-1 inline-block break-all rounded bg-gray-100 px-2 py-1 font-mono text-gray-800">
                      {alta.secreto}
                    </code>
                  </div>
                </div>

                <h2 className="mt-6 text-lg font-bold text-[#1f1218]">2 · Confirma con un código</h2>
                <div className="mt-2 flex flex-col gap-3 sm:flex-row">
                  <input
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    value={codigo}
                    onChange={(e) => setCodigo(e.target.value)}
                    placeholder="123456"
                    className="h-11 w-full rounded-md border border-gray-300 px-3 text-center text-lg tracking-widest focus:border-[#b5368f] focus:outline-none sm:w-48"
                  />
                  <Boton onClick={onActivar} disabled={procesando || !codigo.trim()}>
                    <ShieldCheck className="h-5 w-5" />
                    {procesando ? "Activando…" : "Activar"}
                  </Boton>
                </div>
              </div>
            )}

            {/* Botón para iniciar el alta */}
            {!activado && !alta && (
              <Boton className="mt-6" onClick={onConfigurar} disabled={procesando}>
                <ShieldCheck className="h-5 w-5" />
                {procesando ? "Preparando…" : "Activar verificación en dos pasos"}
              </Boton>
            )}

            {/* Baja */}
            {activado && (
              <div className="mt-6 border-t border-[#f0dced] pt-6">
                <div className="flex items-center gap-2 text-gray-700">
                  <ShieldAlert className="h-5 w-5 text-amber-600" />
                  <h2 className="text-lg font-bold">Desactivar</h2>
                </div>
                <p className="mt-1 text-sm text-gray-600">
                  Para apagar el segundo factor, ingresa un código válido (de la app o de respaldo).
                </p>
                <div className="mt-2 flex flex-col gap-3 sm:flex-row">
                  <input
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    value={codigoBaja}
                    onChange={(e) => setCodigoBaja(e.target.value)}
                    placeholder="Código"
                    className="h-11 w-full rounded-md border border-gray-300 px-3 text-center tracking-widest focus:border-[#b5368f] focus:outline-none sm:w-48"
                  />
                  <Boton
                    className="!bg-amber-600 hover:!bg-amber-700"
                    onClick={onDesactivar}
                    disabled={procesando || !codigoBaja.trim()}
                  >
                    <ShieldOff className="h-5 w-5" />
                    {procesando ? "Desactivando…" : "Desactivar"}
                  </Boton>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </Sidebar>
  );
}
