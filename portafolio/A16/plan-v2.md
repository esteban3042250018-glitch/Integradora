# Plan actualizado v2 — Sistema de Control de Correspondencia del CVDR Durango

**Equipo:** Halcones_dev · **Grupo:** 4B TI BIS  
**Versión:** 2.0 · **Corte de adaptación:** 01/12/2026  
**Línea base conservada:** A07 v1.0  
**Documento relacionado:** `Equipo04_A16_Adaptacion_Control_Cambios.pdf`

## 1. Propósito y criterio de actualización

Esta versión reordena el trabajo pendiente a partir de la comparación de la línea base A07 con el estado documentado en A15 y la inspección del código disponible. No declara como aceptadas funciones que solo cuentan con implementación parcial o pruebas locales. La fecha de cierre propuesta se desplaza al **23/12/2026**; es una propuesta sujeta a aprobación del Product Owner y de los interesados del CVDR. La fecha provisional de presentación de la semana del 11/12 se conserva como punto de revisión, no como aceptación final.

## 2. Criterios de alcance y aceptación

Se mantienen como resultados Must verificables:
1. **OE1 — Registro:** registrar oficios recibidos y enviados, con folio único y datos recuperables; comprobar al menos 30 registros distribuidos en tres años y cero duplicados.
2. **OE2 — Búsqueda:** localizar por folio, asunto, fecha y departamento; ejecutar 20 consultas con resultado correcto y tiempo menor a 60 segundos.
3. **OE3 — Seguimiento:** asignar oficios a una persona responsable y registrar estado e historial; verificar 10 asignaciones y la persistencia de cada transición.
4. **OE4 — Seguridad:** autenticar usuarios y comprobar permisos por rol, incluyendo denegaciones esperadas.
5. **OE5 — Aceptación institucional:** instalar y validar la versión en un entorno autorizado del CVDR, con participación de personal institucional y cierre de observaciones críticas.

La aceptación de los cinco Must requiere evidencia reproducible y revisión del interesado. La compilación o las pruebas unitarias aisladas no sustituyen la aceptación end-to-end. La arquitectura híbrida observada (PostgreSQL para determinados datos y almacenamiento local para documentos/rutas) debe ser ratificada por el Product Owner/CVDR o sustituida por una persistencia canónica aprobada antes de declarar satisfecho OE1.

## 3. Roadmap y Gantt propuestos

| Actividad / entregable | Inicio | Fin | Responsables propuestos | Criterio de salida |
|---|---:|---:|---|---|
| Cerrar alcance, plataforma y fuente de datos | 02/12/2026 | 03/12/2026 | Jaime + Esteban | Decisión escrita del PO/CVDR sobre escritorio, persistencia y operación |
| Corregir archivo archivado y transición de estado | 02/12/2026 | 07/12/2026 | Esteban + Juan Fernando | Adjuntar, guardar, recuperar y descargar; transición e historial demostrados |
| Completar registro de oficios recibidos | 02/12/2026 | 08/12/2026 | Omar + Esteban | Flujo de recibido, folio y metadatos persistidos y recuperables |
| Asignación individual, área y fecha límite | 03/12/2026 | 10/12/2026 | Juan Fernando + Esteban | Asignación autorizada y trazable; denegación de cambio no permitido |
| Búsqueda y medición de 20 consultas | 04/12/2026 | 09/12/2026 | Omar | 20/20 consultas correctas y cada una menor a 60 segundos |
| Entorno aislado, Microsoft Entra y continuidad | 04/12/2026 | 12/12/2026 | Esteban + Jaime | Configuración autorizada; login real y conducta fail-closed comprobados |
| Regresión: 30 casos, 30 registros y 10 asignaciones | 11/12/2026 | 16/12/2026 | Juan Fernando + Ana + Omar | Evidencia de casos, datos, resultados, defectos y regresión |
| Revisión con interesados y cierre de observaciones | 16/12/2026 | 18/12/2026 | Ana + Jaime | Observaciones registradas y decisiones/aceptación trazables |
| Instalación, respaldo y recuperación autorizados | 18/12/2026 | 21/12/2026 | Esteban | Instalación institucional autorizada y ensayo de respaldo/recuperación |
| Aceptación final, guía y demostración | 22/12/2026 | 23/12/2026 | Equipo completo | Aceptación de Must, guía actualizada y demostración verificable |

Las fechas son metas de replaneación, no resultados ya alcanzados. La secuencia conserva la dependencia lógica: primero la decisión de plataforma y los bloqueos de persistencia/estado; después la integración de recibidos, asignación y búsqueda; luego la regresión, revisión institucional y aceptación.

## 4. Cambios respecto a A07 v1.0

- Se mantiene el alcance Must de registro, búsqueda, seguimiento, seguridad y aceptación; se hacen explícitas las capacidades de asignación individual y estados/historial como criterios verificables de OE3.
- Se desplaza la aceptación OE5 del 08/12/2026 (meta original) al 23/12/2026 propuesto, debido a los bloqueos documentados y la necesidad de entorno institucional autorizado.
- Se conserva la presentación de la semana del 11/12 como revisión de avance, no como cierre ni aprobación.
- Se incorpora como puerta de decisión la ratificación de la aplicación de escritorio y del almacenamiento híbrido observado en el repositorio.
- Se priorizan como P1 los flujos de recibidos, asignación, persistencia/recuperación documental, estados e identidad; la medición ampliada y la evaluación de usabilidad se ejecutan después de estabilizar los Must.

## 5. Riesgos, dependencias y condiciones de control

| Riesgo / dependencia | Respuesta de control | Evidencia requerida |
|---|---|---|
| Microsoft Entra o tenant institucional no disponible | Mantener acceso cerrado; no introducir un bypass local no autorizado | Prueba con tenant aprobado y registro de denegación en ausencia de autenticación |
| Persistencia local de documentos no compartida entre equipos | Obtener decisión del PO/CVDR sobre fuente canónica y ubicación aprobada | Prueba de guardar, recuperar y consultar desde el entorno autorizado |
| Flujo de recibidos incompleto | Completar ruta de registro y búsqueda antes de aceptación | 30 registros recuperables, tres años y cero folios duplicados |
| Asignación individual y estados no acreditados | Implementar control por rol, fecha límite e historial | 10 asignaciones y transiciones verificables |
| Instalación y soporte institucional | Programar autorización, respaldo y prueba de recuperación | Aprobación de entorno, bitácora y resultado de restauración |

## 6. Seguimiento e indicadores

El equipo actualizará por sprint: historias Must aceptadas con evidencia, consultas correctas/total, folios duplicados, asignaciones persistidas, transiciones con historial, defectos P1 abiertos, casos end-to-end aprobados y avance del roadmap. La velocidad solo se calculará con puntos terminados y aceptados; no se asignarán puntos retrospectivos a historias sin estimación formal. Toda medición deberá incluir fecha, entorno, muestra, resultado y evidencia reproducible.

## 7. Gobernanza y revisión

Jaime coordina el control de cambios y la comunicación; Esteban lidera persistencia, integración y despliegue; Juan Fernando coordina pruebas funcionales y trazabilidad; Omar desarrolla búsqueda/registro e integración de interfaz; Ana acompaña validación visual, revisión de interesados y documentación de observaciones. La distribución es propuesta según la asignación documentada y debe confirmarse en la reunión de equipo.

**Regla de cierre:** no marcar un Must como terminado por el hecho de que exista código, compile o pase una prueba aislada. El cierre requiere criterio de aceptación, prueba reproducible, evidencia asociada y validación del interesado que corresponda.
