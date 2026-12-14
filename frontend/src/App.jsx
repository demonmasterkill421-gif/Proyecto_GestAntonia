import {BrowserRouter, Routes, Route, Navigate} from 'react-router-dom'
import { Toaster } from 'react-hot-toast'
import { RutaPrivada } from './auth/RutaPrivada'

//Para agregar una página a una ruta seguir estos pasos:

//1. Importar la función de la aplicación con una ruta correcta (la página)
import { Login } from './pages/login'


//ADMIN
import { MainAdmin } from './pages/administrador/main/MainAdmin'
import { ReportesAdmin } from './pages/administrador/reportes/ReportesAdmin'
import {AdminSucursales} from'./pages/administrador/sucursales/admin-sucursales'
import { VentasAdmin } from './pages/administrador/venta/VentasAdmin'
import { AsistenciaAdmin } from './pages/administrador/asistencia/AsistenciaAdmin'
import { Inventario } from "./pages/administrador/inventario/Inventario";
import { RegistrarProducto } from "./pages/administrador/inventario/RegistrarProducto";
import { Precios } from "./pages/administrador/precios/Precios";
import { Usuarios } from "./pages/administrador/usuarios/Usuarios";
import { Respaldos } from "./pages/administrador/respaldos/Respaldos";
import { SeguridadMfa } from "./pages/administrador/seguridad/SeguridadMfa";
import { Instalacion } from "./pages/Instalacion";

//RESERVAS (Equipo 4)
import { Especialistas } from './pages/reservas/especialistas/Especialistas'
import { Comisiones } from './pages/reservas/comisiones/Comisiones'
import { FormEspecialista } from './pages/reservas/especialistas/FormEspecialista'
import { MiAgenda } from './pages/reservas/mi-agenda/MiAgenda'
import Agenda from './pages/reservas/agenda/Agenda'
import BuscarCliente from './pages/reservas/clientes/BuscarCliente'
import Clientes from './pages/reservas/clientes/Clientes'
import { NuevaReserva } from './pages/reservas/reserva/NuevaReserva'
import { DetalleReserva } from './pages/reservas/reserva/DetalleReserva'

//RECEPCIONISTA
import { MainRecepcionista } from './pages/recepcionista/main/MainRecepcionista'
import { RegistrarVenta } from './pages/recepcionista/venta/RegistrarVenta'
import { VentasRecepcionista } from './pages/recepcionista/venta/VentasRecepcionista'
import { AsistenciaRecepcionista } from './pages/recepcionista/asistencia/AsistenciaRecepcionista'

//TRABAJADOR
import { MainTrabajador } from './pages/trabajador/main/MainTrabajador'
import { RegistrarAsistencia } from './pages/trabajador/asistencia/RegistrarAsistencia'



import { AuthProvider, useAuth } from "./auth/AuthContext";
import { INICIO_POR_ROL } from "./config/roles";

//2. Establecer un Route con la url como se ve abajo, DENTRO del grupo del rol que puede entrar
//3. agregar la función exportada

// A1: cualquier dirección que no exista lleva al inicio del rol de la persona.
// Antes mandaba a /login, y el login cierra la sesión al abrirse.
function IrAlInicio() {
  const { usuario, cargando } = useAuth();
  if (cargando) return null; // todavía se está recuperando la sesión
  return <Navigate to={usuario ? (INICIO_POR_ROL[usuario.rol] ?? "/login") : "/login"} replace />;
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>

          {/* LOGIN GLOBAL*/}

          <Route path='/' element={<Navigate to="/login"/>}/> {/* No se ingresa a la ruta raíz, en su caso, la lleva a login automáticamente*/}
          <Route path='/instalacion' element={<Instalacion />} /> {/* Primera administradora (base sin usuarios) */}
          <Route path='/login' element={<Login />} /> {/* Renderización de la página Login*/}


          {/* 1. ADMINISTRADOR: solo entra el rol ADMIN */}
          <Route element={<RutaPrivada roles={["ADMIN"]} />}>
            <Route path='/admin/inicio' element={< MainAdmin/>}/>
            <Route path='/admin/locales' element={< AdminSucursales/>}/>
            <Route path='/admin/ventas' element={<VentasAdmin/>}/>
            <Route path='/admin/asistencia' element={<AsistenciaAdmin/>}/>
            <Route path='/admin/reportes' element={<ReportesAdmin/>} /> {/* La ruta que usa el Sidebar */}
            <Route path='/reportes' element={<ReportesAdmin/>} /> {/* Ruta original del equipo, se mantiene por si la usan en otro lado */}
            <Route path="/admin/inventario" element={<Inventario />}/>
            <Route path="/admin/inventario/registrar" element={<RegistrarProducto />}/>
            <Route path="/admin/precios" element={<Precios />}/>
            <Route path="/admin/usuarios" element={<Usuarios />}/>
            <Route path="/admin/respaldos" element={<Respaldos />}/>
            <Route path="/admin/seguridad" element={<SeguridadMfa />}/>
            {/* Reservas (Equipo 4) · 3.8c: especialistas por local */}
            <Route path='/especialistas' element={<Especialistas/>} />
            <Route path='/especialistas/nueva' element={<FormEspecialista/>} />
            <Route path='/especialistas/:id/editar' element={<FormEspecialista/>} />
            <Route path='/admin/comisiones' element={<Comisiones/>} /> {/* P-07 · Comisiones (Reservas, Equipo 4) */}
          </Route>


          {/* 2. RECEPCIONISTA: solo entra el rol RECEP */}
          <Route element={<RutaPrivada roles={["RECEP"]} />}>
            <Route path='/recepcionista/inicio' element={< MainRecepcionista/>} />
            <Route path='/recepcionista/registrar-venta' element={< RegistrarVenta/>} />
            <Route path='/recepcionista/ventas' element={<VentasRecepcionista/>} />
            <Route path='/recepcionista/asistencia' element={<AsistenciaRecepcionista/>} />
            <Route path='/recepcionista/seguridad' element={<SeguridadMfa />}/>
          </Route>

          {/* 3. TRABAJADOR: solo entra el rol TRAB */}
          <Route element={<RutaPrivada roles={["TRAB"]} />}>
            <Route path='/especialista/inicio' element={<MainTrabajador/>} />
            <Route path='/especialista/agenda' element={<MiAgenda/>} /> {/* Reservas (Equipo 4): su propio día, solo lectura */}
          </Route>

          {/* 4. RESERVAS (Equipo 4): ADMIN y RECEP · 3.8a Cristian */}
          <Route element={<RutaPrivada roles={["ADMIN", "RECEP"]} />}>
            <Route path='/agenda' element={<Agenda/>} />
            <Route path='/agenda/clientes' element={<BuscarCliente/>} />
            <Route path='/clientes' element={<Clientes/>} /> {/* Pantalla Clientes: buscar, histórico y datos */}
            <Route path='/agenda/nueva' element={<NuevaReserva/>} />
            <Route path='/agenda/reservas/:id' element={<DetalleReserva/>} />
          </Route>

          {/* M5: Registro por QR compartido entre trabajadoras y recepcionistas */}
          <Route element={<RutaPrivada roles={["TRAB", "RECEP"]} pedirCambioDeCuenta />}> {/* Con otra cuenta abierta (ej. admin) ofrece cambiar de cuenta en vez de ir a su menú */}
            <Route path='/trabajador/asistencia' element={<RegistrarAsistencia />} />
          </Route>

          <Route path="*" element={<IrAlInicio />} /> {/* A1: dirección inexistente → inicio del rol (sin cerrar la sesión) */}

        </Routes>

        {/* Avisos (toasts): abajo al centro, grandes. Verde = éxito, rojo = error */}
        <Toaster
          position="bottom-center"
          containerStyle={{ bottom: 32 }}
          toastOptions={{
            duration: 3500,
            style: {
              padding: "16px 24px",
              fontSize: "1.2rem",
              fontWeight: 600,
              borderRadius: "16px",
              maxWidth: "90vw",
              boxShadow: "0 10px 25px rgba(0, 0, 0, 0.2)",
            },
            success: {
              style: { background: "#16a34a", color: "#ffffff" },
              iconTheme: { primary: "#ffffff", secondary: "#16a34a" },
            },
            error: {
              style: { background: "#dc2626", color: "#ffffff" },
              iconTheme: { primary: "#ffffff", secondary: "#dc2626" },
            },
          }}
        />
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;