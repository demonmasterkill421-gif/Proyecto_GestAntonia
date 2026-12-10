import { Sidebar } from "../../../components/Sidebar";
import { TituloAnimado } from "../../../components/TituloAnimado";
import { PanelAtajo } from "../../../components/PanelAtajo";
import { useTitulo } from "../../../hooks/useTitulo";

import {
  ShoppingBag,
  UserCheck,
  CalendarDays,
  Users,
  Store,
  Package,
  ChartColumn,
  Tags,
  UserCog,
  DatabaseBackup,
  ShieldCheck,
} from "lucide-react";

export function MainAdmin() {
  useTitulo("Inicio");

  return (
    <Sidebar fondo="bg-[#f1cfe4]">
      <TituloAnimado />

      {/* auto-rows-fr: todas las filas igual de altas, aunque la descripción de una tarjeta ocupe una sola línea */}
      <div className="mt-6 grid gap-5 lg:grid-cols-2 lg:auto-rows-fr">
        <PanelAtajo
          titulo="Ventas"
          descripcion="Visualizar las ventas de mis locales y descargar la información"
          boton="Ver ventas"
          ruta="/admin/ventas"
          icono={ShoppingBag}
          destacado
        />

        <PanelAtajo
          titulo="Asistencia"
          descripcion="Mira quién llegó, corrige horarios y descarga el Excel"
          boton="Ver asistencia"
          ruta="/admin/asistencia"
          icono={UserCheck}
        />

        {/* Agenda y Especialistas (módulo de Reservas, Equipo 4). La tarjeta «Comisiones» se quitó:
            las comisiones las calcula Ventas con el % de cada servicio definido en Especialistas. */}
        <PanelAtajo
          titulo="Agenda"
          descripcion="Las citas y horas agendadas"
          boton="Ver agenda"
          ruta="/agenda"
          icono={CalendarDays}
        />

        <PanelAtajo
          titulo="Especialistas"
          descripcion="Tu equipo de trabajo"
          boton="Ver especialistas"
          ruta="/especialistas"
          icono={Users}
        />

        <PanelAtajo
          titulo="Locales"
          descripcion="Administra tus sucursales"
          boton="Ver locales"
          ruta="/admin/locales"
          icono={Store}
        />

        <PanelAtajo
          titulo="Inventario"
          descripcion="Revisa el stock de productos e insumos"
          boton="Ver inventario"
          ruta="/admin/inventario"
          icono={Package}
        />

        <PanelAtajo
          titulo="Reportes"
          descripcion="Resumen y gráficos de tu negocio"
          boton="Ver reportes"
          ruta="/admin/reportes"
          icono={ChartColumn}
        />

        {/* Mismos íconos que en el menú lateral */}
        <PanelAtajo
          titulo="Precios"
          descripcion="Precio base y precio de cada local"
          boton="Ver precios"
          ruta="/admin/precios"
          icono={Tags}
        />

        <PanelAtajo
          titulo="Usuarios"
          descripcion="Recepcionistas y administradoras"
          boton="Ver usuarios"
          ruta="/admin/usuarios"
          icono={UserCog}
        />

        <PanelAtajo
          titulo="Respaldos"
          descripcion="Copias de seguridad de la base de datos"
          boton="Ver respaldos"
          ruta="/admin/respaldos"
          icono={DatabaseBackup}
        />

        <PanelAtajo
          titulo="Seguridad"
          descripcion="Verificación en dos pasos (MFA)"
          boton="Ver seguridad"
          ruta="/admin/seguridad"
          icono={ShieldCheck}
        />
      </div>
    </Sidebar>
  );
}