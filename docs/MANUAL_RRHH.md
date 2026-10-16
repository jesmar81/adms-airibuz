# Manual de Operaciones para Recursos Humanos (RRHH)
## Sistema ADMS Reloj Checador — ZKTeco SilkFP-100TA

Bienvenido al manual de usuario del **Sistema ADMS Reloj Checador**. Esta guía está diseñada para que el personal de Recursos Humanos, Jefaturas de Departamento y Administradores de Nómina puedan operar la plataforma con total autonomía.

---

## Contenido del Manual

1. [Acceso al Sistema y Autenticación](#1-acceso-al-sistema-y-autenticación)
2. [Navegación del Dashboard Ejecutivo](#2-navegación-del-dashboard-ejecutivo)
3. [Mission Control: Monitor de Asistencia en Vivo](#3-mission-control-monitor-de-asistencia-en-vivo)
4. [Gestión de Personal y Enrolamiento Biométrico Remoto](#4-gestión-de-personal-y-enrolamiento-biométrico-remoto)
5. [Configuración de Turnos y Tolerancias](#5-configuración-de-turnos-y-tolerancias)
6. [Generación y Exportación de Pre-Nómina](#6-generación-y-exportación-de-pre-nómina)
7. [Preguntas Frecuentes y Resolución de Incidencias](#7-preguntas-frecuentes-y-resolución-de-incidencias)

---

## 1. Acceso al Sistema y Autenticación

El sistema es una aplicación web accesible desde cualquier navegador moderno (Google Chrome, Mozilla Firefox, Microsoft Edge, Safari) conectado a la red corporativa.

- **Dirección Web de Acceso**: `http://localhost:8080` (o `http://<IP_SERVIDOR>:8080` desde cualquier equipo de la red local).
- **Pantalla de Inicio de Sesión**: Ingrese sus credenciales corporativas autorizadas:
  - **Correo Institucional / Usuario**: `admin@empresa.com`
  - **Contraseña**: `PasswordSeguro123!`
- Haga clic en **"Iniciar Sesión"**. El sistema generará una sesión encriptada (JWT) con una duración continua de 8 horas sin requerir reautenticación.

> [!NOTE]
> En la esquina superior derecha de la interfaz siempre podrá visualizar su perfil activo y el rol asignado. Para finalizar su jornada laboral en el sistema, presione el botón **"Cerrar Sesión"**.

---

## 2. Navegación del Dashboard Ejecutivo

Al iniciar sesión, accederá al **Panel Ejecutivo de Asistencia**, que resume la actividad de la organización en tiempo real:

### 2.1. Indicadores Clave (KPIs)
En la parte superior encontrará 4 tarjetas dinámicas:
1. **Total Checadas Hoy**: Volumen acumulado de marcajes registrados en la fecha corriente por todos los empleados.
2. **Porcentaje de Puntualidad**: Tasa porcentual de colaboradores que ingresaron dentro de su horario de tolerancia.
3. **Retardos del Día**: Cantidad de colaboradores que excedieron la tolerancia pactada.
4. **Faltas / Sin Checada**: Número de colaboradores asignados a turno activo que no han registrado entrada el día de hoy.

### 2.2. Estado de Terminales Físicas
Un listado de los relojes checadores ZKTeco instalados en sucursal o planta:
- **Punto Verde (Online)**: El reloj tiene enlace activo con el servidor y transmite en tiempo real.
- **Punto Rojo (Offline)**: El reloj no ha respondido en el último intervalo de sondeo (revisar energía o cable de red).
- **Contadores de Hardware**: Usuarios registrados, huellas digitales y total histórico de checadas en memoria.

---

## 3. Mission Control: Monitor de Asistencia en Vivo

El módulo **Mission Control** (`/live` o botón **"Abrir Mission Control"**) es la herramienta central para vigilancia y recepción en accesos de personal.

### 3.1. Transmisión Continua con WebSockets
A diferencia de los sistemas tradicionales donde se requería presionar F5 para actualizar, Mission Control se conecta mediante un socket permanente (`/api/v1/ws/attendances`). Cada vez que un empleado coloca su dedo en el sensor del reloj SilkFP-100TA, su fotografía/ficha aparece en pantalla en **menos de 100 milisegundos**.

### 3.2. Campana Sonora Configurable (Auditoría Acústica)
En la barra superior de Mission Control se ubica el botón de campanada:
- **Campanada Activa (Ícono Campana Verde)**: Emite un tono sonoro agradable cada vez que entra un marcaje válido.
- **Silenciado (Ícono Campana Tachada)**: La recepción de marcajes se realiza de forma 100% visual y silenciosa.
- *Para alternar entre ambos modos, simplemente haga clic en el botón.*

### 3.3. Filtros y Búsqueda en Vivo
En la parte superior del listado de marcajes dispone de:
- **Buscador Dinámico**: Ingrese el número de PIN o apellido del colaborador para aislar sus movimientos.
- **Filtro Rápido**:
  - **Todos**: Muestra la totalidad de transacciones.
  - **Entradas**: Aísla únicamente los marcajes de ingreso matutino / de jornada.
  - **Salidas**: Aísla salidas a comida o fin de turno.
  - **Retardos**: Destaca exclusivamente a los colaboradores que ingresaron fuera de horario.

---

## 4. Gestión de Personal y Enrolamiento Biométrico Remoto

El módulo **Personal** (`/employees`) permite registrar nuevos colaboradores, actualizar sus datos y dar de alta sus huellas digitales de forma remota sin necesidad de manipular la pantalla física del reloj checador.

### 4.1. Alta de Nuevo Colaborador
1. Haga clic en el botón **"Nuevo Empleado"** en la esquina superior derecha.
2. Complete los campos del formulario:
   - **PIN / ID de Empleado**: Número entero único que identifica al trabajador (ej. `27`, `268`).
   - **Nombre Completo**: Nombre y apellidos del colaborador (admite nombres largos sin truncar).
   - **Terminal Asignada**: Seleccione el reloj checador base donde opera habitualmente el colaborador.
   - **Privilegios**:
     - *Usuario Regular*: Empleado estándar que únicamente checa asistencia.
     - *Administrador*: Permite al usuario acceder al menú de configuración en la terminal física si fuera necesario.
   - **Contraseña (Opcional)**: Clave numérica de 6 dígitos si el empleado tiene permiso para checar con teclado.
3. Presione **"Guardar Empleado"**.
   - *El sistema guardará el registro en la base de datos y encolará automáticamente la orden `DATA UPDATE USERINFO` hacia el reloj checador.*

### 4.2. Visualizador Interactivo de 10 Dedos (SilkID)
Para enrolar la huella digital de un empleado:
1. En la tabla de empleados, localice al colaborador y presione el botón de la huella (**"Enrolar Huella"**).
2. Se abrirá la ventana emergente con el **Visualizador Biométrico de 10 Dedos**:
   - **Mano Izquierda**:
     - FID 0: Pulgar Izquierdo (`PUL-I`)
     - FID 1: Índice Izquierdo (`IND-I`)
     - FID 2: Medio Izquierdo (`MED-I`)
     - FID 3: Anular Izquierdo (`ANU-I`)
     - FID 4: Meñique Izquierdo (`MEÑ-I`)
   - **Mano Derecha**:
     - FID 5: Pulgar Derecho (`PUL-D`)
     - FID 6: Índice Derecho (`IND-D`)
     - FID 7: Medio Derecho (`MED-D`)
     - FID 8: Anular Derecho (`ANU-D`)
     - FID 9: Meñique Derecho (`MEÑ-D`)
3. Los dedos ya enrolados se iluminan con borde verde. Seleccione el dedo libre que se registrará (se recomienda habitualmente el **Índice Derecho (FID 6)** o **Pulgar Derecho (FID 5)**).

### 4.3. Proceso de Calibración en 3 Toques
1. Presione **"Iniciar Enrolamiento Remoto"**.
2. El sistema enviará la orden `ENROLL_FP` a la terminal ZKTeco seleccionada.
3. El colaborador debe colocarse frente a la terminal física:
   - La pantalla del reloj checador emitirá un pitido y solicitará colocar el dedo.
   - El colaborador debe presionar el dedo en el sensor óptico SilkID **3 veces consecutivas**.
   - Cada toque calibrará la imagen, calculará minucias y construirá la plantilla biométrica.
4. Una vez completado el tercer toque:
   - El reloj confirmará con voz/pantalla: *"Correcto"* o *"Inscripción Exitosa"*.
   - El sistema recibirá la plantilla dactilar encriptada, la cifrará con **AES-256-GCM** y actualizará el visualizador de 10 dedos a estado enrolado.

> [!TIP]
> Si un empleado presenta desgaste dactilar por trabajo rudo o resequedad, se aconseja enrolar dos dedos distintos (ej. Índice Derecho y Pulgar Izquierdo) como huella de respaldo.

---

## 5. Configuración de Turnos y Tolerancias

El módulo **Turnos y Horarios** (`/schedules`) define la jornada laboral esperada y los parámetros de evaluación de asistencia.

### 5.1. Creación de una Plantilla de Turno
1. Presione el botón **"Nuevo Turno"**.
2. Especifique los valores:
   - **Nombre del Turno**: Ej. *"Operativo Matutino"*, *"Administrativo Central"*, *"Vespertino"*.
   - **Hora de Entrada**: Ej. `08:00`.
   - **Hora de Salida**: Ej. `17:00`.
   - **Tolerancia de Gracia (Minutos)**: Por defecto **`10` minutos**. Checadas entre `08:01` y `08:10` se consideran puntuales (Asistencia Normal).
   - **Retardo Mayor (Minutos)**: Por defecto **`30` minutos**. Checadas entre `08:11` y `08:30` se marcan como *Retardo Menor*. Checadas posteriores a `08:30` se clasifican como *Retardo Mayor / Incidencia*.
   - **Días Laborales**: Seleccione los días aplicables (Lunes a Viernes, o Lunes a Sábado).
3. Guarde el turno.

### 5.2. Asignación de Turnos a Empleados
1. En la vista de turnos, seleccione **"Asignar Turno"**.
2. Elija al colaborador de la lista desplegable y el turno correspondiente.
3. Defina la **Fecha de Inicio** de la vigencia (y Fecha de Fin si es un turno temporal o rotativo).
4. Confirme la asignación. A partir de esa fecha, el motor de consolidación evaluará sus checadas contra ese horario.

### 5.3. Reglas del Motor de Consolidación Determinista
El cálculo nocturno o manual evalúa automáticamente cada jornada:
- **Normal**: Entrada dentro de la hora oficial + tolerancia de gracia, y salida registrada.
- **Retardo**: Entrada posterior a la tolerancia de gracia pero anterior al límite de retardo mayor. Se computan los minutos exactos de diferencia.
- **Incidencia**: Marcaje de entrada sin salida registrada ("omisión de checada"), o retardo que excede el límite de retardo mayor.
- **Falta**: Empleado con turno programado en día laboral que no presenta ningún marcaje.
- **Día Libre**: Fechas no laborales según el turno (ej. Domingo).

---

## 6. Generación y Exportación de Pre-Nómina

El módulo **Reportes** (`/reports`) permite auditar el cumplimiento del personal y exportar la pre-nómina consolidada para su entrega a contabilidad o sistemas ERP.

### 6.1. Filtros de Consulta
En la barra de herramientas puede parametrizar:
- **Rango de Fechas**: Seleccione el periodo de corte (semana, quincena o mes).
- **Filtro por Empleado**: Busque por PIN o nombre si desea auditar un caso específico.
- **Filtro por Estado**: Aísle únicamente registros con *Retardo*, *Falta* o *Incidencia*.

### 6.2. Recálculo Asíncrono de Jornadas
Si un empleado olvidó checar y se le justificó una incidencia, o si se cambió el turno de forma retroactiva:
1. Ajuste el rango de fechas en pantalla.
2. Presione el botón **"Recalcular Asistencias"**.
3. El sistema disparará una tarea asíncrona con Celery que re-evaluará todos los marcajes del periodo y actualizará los resúmenes en cuestión de segundos.

### 6.3. Exportación a Excel y CSV (Compatibilidad UTF-8)
El sistema incluye exportación optimizada para no corromper caracteres especiales en español (acentos, letra ñ):
- **Botón "Exportar Nómina Excel"**: Descarga inmediata de la hoja de cálculo con codificación **UTF-8 con BOM (`\uFEFF`)**. Al abrir el archivo en Microsoft Excel, los nombres como *RAMÍREZ*, *PEÑA* o *ÁNGEL* se muestran perfectamente sin caracteres extraños.
- **Botón "Exportar CSV"**: Archivo delimitado por comas estándar para importación directa en SAP, CONTPAQi o Nómina 2000.

#### Columnas Incluidas en la Pre-Nómina:
1. `Fecha`: Día de la jornada (AAAA-MM-DD).
2. `PIN`: Número identificador del colaborador.
3. `Empleado`: Nombre completo registrado.
4. `Turno`: Nombre del horario laboral asignado.
5. `Entrada`: Hora exacta del primer marcaje del día.
6. `Salida`: Hora exacta del último marcaje del día.
7. `Horas Trabajadas`: Duración efectiva calculada en horas y decimales (ej. `8.25`).
8. `Retardo (min)`: Minutos acumulados de demora sobre la hora de entrada.
9. `Estado`: NORMAL / RETARDO / FALTA / INCIDENCIA / DÍA LIBRE.
10. `Notas`: Observaciones del sistema (ej. *"Omisión de checada de salida"* o *"Retardo mayor severo (42 mins)"*).

---

## 7. Preguntas Frecuentes y Resolución de Incidencias

### ¿Qué hacer si un empleado checó varias veces al entrar?
El sistema cuenta con un mecanismo de **idempotencia estricta**. Si un empleado marca dos o tres veces seguidas por duda, el motor solo toma la primera checada como hora válida de entrada y descarta las repeticiones consecutivas sin duplicar registros.

### ¿Por qué una checada aparece con estado "Incidencia"?
Ocurre cuando el empleado registró su entrada pero olvidó checar al retirarse de la empresa. En el reporte figurará la entrada, pero las horas trabajadas permanecerán en cero hasta que RRHH valide y justifique la salida.

### ¿Cómo justificar una falta por incapacidad o permiso?
En el módulo de Reportes, localice la fila de la jornada y utilice la opción de notas para asentar el folio del comprobante médico o autorización de permiso.
