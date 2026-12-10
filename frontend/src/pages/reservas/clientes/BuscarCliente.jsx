import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Search, UserPlus } from "lucide-react";
import { buscarCliente, crearCliente } from "../../../api/reservas.api";
import { useTitulo } from "../../../hooks/useTitulo";
import { Sidebar } from "../../../components/Sidebar";
import { BotonWhatsApp } from "../comun/BotonWhatsApp";
import { MENSAJES } from "../comun/whatsapp";
import { AvisoObservacion } from "../comun/AvisoObservacion";
import {
  BOTON_PRIMARIO, CAMPO, ETIQUETA, SECCION, SUBTITULO_PAGINA, TARJETA, TEXTO_ERROR, TITULO_PAGINA,
} from "../comun/estilos";
import { GestionCliente } from "./GestionCliente";

// Buscar a la clienta por teléfono o registrarla. Se usa en la ventana «Agendar» de la agenda
// y en la página /agenda/clientes. onElegir(id) recibe la clienta elegida o recién registrada.
export function PanelBuscarCliente({ onElegir }) {
  const [telefonoBuscado, setTelefonoBuscado] = useState("");
  const [clienteEncontrado, setClienteEncontrado] = useState(null);
  const [busquedaRealizada, setBusquedaRealizada] = useState(false);
  const [cargando, setCargando] = useState(false);

  const [nombre, setNombre] = useState("");
  const [telefonoNuevo, setTelefonoNuevo] = useState("");
  const [consentimiento, setConsentimiento] = useState(false);

  const [errores, setErrores] = useState({});

  const manejarBusqueda = async (e) => {
    e.preventDefault();
    if (!telefonoBuscado) return;

    setCargando(true);
    setErrores({});
    setClienteEncontrado(null);

    try {
      const respuesta = await buscarCliente(telefonoBuscado);
      if (respuesta.data.length > 0) {
        setClienteEncontrado(respuesta.data[0]);
      } else {
        setTelefonoNuevo(telefonoBuscado);
      }
      setBusquedaRealizada(true);
    } catch (error) {
      if (error.response?.data) setErrores(error.response.data);
    } finally {
      setCargando(false);
    }
  };

  const manejarRegistro = async (e) => {
    e.preventDefault();
    if (!consentimiento) {
      setErrores({ consentimiento: ["Debe aceptar el uso de datos (Ley 19.628)."] });
      return;
    }
    setCargando(true);
    setErrores({});
    try {
      const respuesta = await crearCliente({ nombre, telefono: telefonoNuevo, consentimiento: true });
      onElegir(respuesta.data.id);
    } catch (error) {
      if (error.response?.data) setErrores(error.response.data);
    } finally {
      setCargando(false);
    }
  };

  return (
    <div className="text-[#1f1218]">
      <form onSubmit={manejarBusqueda} className="flex items-end gap-2">
        <div className="flex-grow">
          <label htmlFor="buscar-telefono" className={ETIQUETA}>Teléfono de la clienta</label>
          <input
            id="buscar-telefono"
            type="tel"
            maxLength={20}
            autoFocus
            placeholder="+56 9 1234 5678"
            value={telefonoBuscado}
            onChange={(e) => setTelefonoBuscado(e.target.value)}
            className={CAMPO}
          />
        </div>
        <button type="submit" disabled={cargando} className={`${BOTON_PRIMARIO} h-12`}>
          <Search size={18} aria-hidden="true" /> {cargando ? "Buscando…" : "Buscar"}
        </button>
      </form>
      {errores.telefono && !busquedaRealizada && <p className={TEXTO_ERROR}>{errores.telefono[0]}</p>}

      {busquedaRealizada && (
        <div className="mt-5 border-t border-[#f0cfe3] pt-5">
          {clienteEncontrado ? (
            <div className="rounded-2xl border border-[#e6b8d4] bg-[#fbeef6] p-4">
              <h3 className="mb-2 text-lg font-bold text-[#a8238f]">Clienta encontrada</h3>
              <p className="mb-1"><span className="font-semibold text-[#9c2d7b]">Nombre:</span> {clienteEncontrado.nombre}</p>
              <AvisoObservacion texto={clienteEncontrado.observacion} />
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <p><span className="font-semibold text-[#9c2d7b]">Teléfono:</span> {clienteEncontrado.telefono}</p>
                <BotonWhatsApp
                  telefono={clienteEncontrado.telefono}
                  texto="Escribir por WhatsApp"
                  mensaje={MENSAJES.saludo.texto(clienteEncontrado)}
                />
              </div>

              {/* Corregir sus datos o, a pedido de ella, eliminarlos (ley 21.719) */}
              <GestionCliente
                key={clienteEncontrado.id}
                cliente={clienteEncontrado}
                onActualizada={setClienteEncontrado}
                onEliminada={() => {
                  setClienteEncontrado(null);
                  setBusquedaRealizada(false);
                  setTelefonoBuscado("");
                }}
              />

              <button type="button" onClick={() => onElegir(clienteEncontrado.id)} className={`${BOTON_PRIMARIO} w-full`}>
                Confirmar y agendar
              </button>
            </div>
          ) : (
            <div>
              <h3 className="mb-4 flex items-center gap-2 text-lg font-bold text-[#a8238f]">
                <UserPlus size={20} aria-hidden="true" /> Clienta no encontrada. Registrar nueva:
              </h3>
              <form onSubmit={manejarRegistro} noValidate>
                <div className="mb-4">
                  <label htmlFor="nueva-nombre" className={ETIQUETA}>Nombre completo</label>
                  <input id="nueva-nombre" type="text" value={nombre} onChange={(e) => setNombre(e.target.value)} className={CAMPO} />
                  {errores.nombre && <p className={TEXTO_ERROR}>{errores.nombre[0]}</p>}
                </div>
                <div className="mb-4">
                  <label htmlFor="nueva-telefono" className={ETIQUETA}>Teléfono</label>
                  <input id="nueva-telefono" type="tel" maxLength={20} value={telefonoNuevo} onChange={(e) => setTelefonoNuevo(e.target.value)} className={CAMPO} />
                  {errores.telefono && <p className={TEXTO_ERROR}>{errores.telefono[0]}</p>}
                </div>
                <label htmlFor="consentimiento" className="mb-1 flex items-center gap-2 text-base font-semibold text-[#9c2d7b]">
                  <input
                    id="consentimiento"
                    type="checkbox"
                    checked={consentimiento}
                    onChange={(e) => setConsentimiento(e.target.checked)}
                    className="h-5 w-5 accent-[#b5368f]"
                  />
                  Acepta el uso de sus datos (Ley 19.628 / 21.719)
                </label>
                {errores.consentimiento && <p className={TEXTO_ERROR}>{errores.consentimiento[0]}</p>}
                <button type="submit" disabled={cargando} className={`${BOTON_PRIMARIO} mt-5 w-full`}>
                  {cargando ? "Registrando…" : "Registrar y continuar"}
                </button>
              </form>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// Página /agenda/clientes (se sigue pudiendo abrir directo; desde la agenda se usa la ventana «Agendar»)
export default function BuscarCliente() {
  useTitulo("Buscar Cliente");
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const especialistaId = searchParams.get("especialista") || "";
  const inicio = searchParams.get("inicio") || "";

  const irANuevaReserva = (clienteId) => {
    let url = `/agenda/nueva?cliente=${clienteId}`;
    if (especialistaId) url += `&especialista=${especialistaId}`;
    if (inicio) url += `&inicio=${inicio}`;
    navigate(url);
  };

  return (
    <Sidebar>
      <div className="mx-auto max-w-2xl">
        <h1 className={TITULO_PAGINA}>Buscar clienta</h1>
        <p className={`${SUBTITULO_PAGINA} mb-6`}>Busca por teléfono o regístrala para agendar.</p>
        <section className={SECCION}>
          <div className={TARJETA}>
            <PanelBuscarCliente onElegir={irANuevaReserva} />
          </div>
        </section>
      </div>
    </Sidebar>
  );
}
