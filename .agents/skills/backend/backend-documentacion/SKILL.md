---
name: backend-documentacion
description: Skill 04 del proyecto backend. Define cómo crear, organizar, mantener y validar la documentación técnica en docs/ (backend-architecture.md con el árbol de carpetas, module-responsibilities.md, architecture-decisions.md, docs/modules, docs/integrations y development/conventions.md), con una única fuente de verdad por tema, sin duplicar reglas de las otras skills y sin documentar como existente lo que no lo está. Úsala SIEMPRE que se vaya a escribir o actualizar documentación, registrar una decisión arquitectónica, documentar un módulo o una integración externa, actualizar el árbol de carpetas tras crear, mover o eliminar archivos, o revisar si la documentación coincide con el código, aunque el usuario solo diga "documenta esto", "actualiza el README" o "agrega un módulo nuevo". Se complementa con backend-arquitectura (Skill 01), backend-contrato-http (Skill 02) y backend-logging-trazabilidad (Skill 03).
---

# Skill 04: Documentación técnica del backend

## 1. Objetivo

Establecer cómo crear, organizar, mantener y validar la documentación técnica del backend para que describa fielmente el sistema, facilite su desarrollo y evite contradicciones entre documentos.

La documentación debe permitir comprender:

- La arquitectura general del backend.
- Las responsabilidades de cada módulo.
- Las decisiones técnicas y sus motivos.
- El funcionamiento y los límites de las integraciones externas.
- Las convenciones de desarrollo.
- La estructura de carpetas y la ubicación adecuada de los archivos.
- Los cambios que deben reflejarse en la documentación cuando evoluciona el código.

La documentación es parte del mantenimiento del sistema. Debe actualizarse junto con los cambios que afecten a lo que describe.

## 2. Principios generales

### 2.1. La documentación debe describir el sistema real

Documentar el comportamiento y la estructura existentes, no una implementación imaginada ni una estructura futura presentada como si ya estuviera implementada.

Antes de modificar documentación:

1. Inspeccionar los archivos y directorios existentes.
2. Revisar el código relacionado con el cambio.
3. Consultar la documentación técnica vigente.
4. Identificar las diferencias entre lo documentado y lo implementado.
5. Actualizar únicamente el contenido afectado, manteniendo la coherencia del conjunto.

Si no es posible verificar un comportamiento, una dependencia o una estructura, indicarlo explícitamente como pendiente de confirmar.

### 2.2. Una única fuente de verdad por responsabilidad

Cada tema debe tener un documento principal que sea su fuente de verdad.

Las demás partes de la documentación deben enlazarlo o resumirlo únicamente cuando sea necesario para comprender su propio contenido.

No copiar extensamente las mismas reglas en varios documentos, porque las copias pueden quedar desactualizadas y generar contradicciones.

### 2.3. Simplicidad primero

Crear documentación cuando aporte valor real.

No generar archivos vacíos, documentos redundantes ni estructuras documentales excesivamente complejas para un proyecto pequeño.

Cuando un documento existente pueda ampliarse de forma clara, hacerlo antes de crear otro documento para el mismo propósito.

### 2.4. Cambios documentales verificables

Cuando una modificación del código afecte a la arquitectura, las responsabilidades de los módulos, las integraciones, las convenciones o la estructura del repositorio, actualizar los documentos correspondientes dentro del mismo cambio de desarrollo.

Un cambio estructural no está completamente documentado hasta que el árbol de carpetas y las explicaciones afectadas reflejen el estado actualizado del proyecto.

### 2.5. Respetar las convenciones existentes

Antes de introducir una nueva organización, comprobar si el repositorio ya tiene una convención establecida.

No reorganizar archivos ni renombrar directorios únicamente para que coincidan con un ejemplo documental. Si la estructura existente es válida y compatible con la arquitectura acordada, conservarla.

Cualquier reorganización relevante debe estar justificada y autorizada cuando exceda el alcance del cambio solicitado.

## 3. Fuentes de verdad y relación con las demás skills

Esta skill define cómo organizar, redactar, mantener y validar la documentación técnica. No sustituye las reglas especializadas de las demás skills.

| Documento o skill | Responsabilidad principal |
|---|---|
| **Skill 01 — Arquitectura y diseño del backend** | Define la arquitectura, las capas, los límites de los módulos, la persistencia y los criterios de organización del código. |
| **Skill 02 — Contrato HTTP y convenciones de endpoints** | Define los contratos HTTP, los formatos de respuesta, los estados y las convenciones de los endpoints. |
| **Skill 03 — Logging, errores y trazabilidad** | Define las reglas de registro, gestión de errores, contexto y trazabilidad. |
| **Skill 04 — Documentación técnica del backend** (esta skill) | Define dónde documentar esos temas, cómo mantener su documentación y cómo comprobar su coherencia. |

Reglas de aplicación:

1. No redefinir en esta skill las decisiones arquitectónicas que corresponden a la skill de arquitectura.
2. No crear un contrato HTTP alternativo ni volver a especificar sus convenciones aquí.
3. No duplicar las reglas operativas de logging y errores. Documentar sus decisiones y su implementación en los lugares correspondientes.
4. Si se detecta una contradicción entre documentos, identificar qué fuente de verdad corresponde al tema y corregir los documentos dependientes.
5. Si una decisión técnica cambia, actualizar primero la fuente de verdad afectada y después los documentos que dependen de ella.
6. No considerar que una regla está aprobada únicamente porque aparezca en un ejemplo o en un documento secundario.

## 4. Estructura documental y árbol de carpetas del backend

### 4.1. Ubicación de la documentación

La documentación técnica del backend se organiza bajo `docs/`, de acuerdo con las siguientes responsabilidades:

```
docs/
├── architecture/
│   ├── backend-architecture.md
│   ├── module-responsibilities.md
│   └── architecture-decisions.md
├── modules/
├── integrations/
└── development/
    └── conventions.md
```

Esta estructura es la referencia documental acordada para el proyecto y coincide con la sección `docs/` del árbol de la Skill 01. Debe contrastarse con el repositorio real antes de crear, mover o eliminar archivos.

No se debe asumir que todos los documentos o directorios están implementados simplemente porque aparezcan en este árbol. Se debe verificar su existencia.

### 4.2. Responsabilidad de cada ubicación

#### `docs/architecture/backend-architecture.md`

Es la fuente de verdad para la arquitectura general del backend.

Debe describir, según corresponda:

- El estilo arquitectónico y sus principios.
- Las tecnologías principales y su función.
- La organización de las capas y los módulos.
- Los componentes transversales.
- El flujo general de una solicitud.
- El árbol de carpetas de referencia actualizado.
- Las reglas de dependencia entre capas y módulos.
- Las convenciones arquitectónicas que determinan dónde deben ubicarse los componentes.
- Los enlaces a documentos especializados.

El árbol general de carpetas del backend debe mantenerse en este documento para evitar que existan varias copias completas que evolucionen de forma independiente. En un proyecto nuevo, se parte del árbol de referencia de la Skill 01, ajustado al estado real del repositorio.

Cuando la estructura cambie, actualizar este árbol para reflejar el estado real del repositorio, distinguiendo los componentes existentes de los propuestos o previstos cuando sea necesario.

#### `docs/architecture/module-responsibilities.md`

Es la fuente de verdad para las responsabilidades y los límites de los módulos.

Debe indicar:

- Qué responsabilidad funcional tiene cada módulo.
- Qué funcionalidades quedan fuera de su alcance.
- Qué dependencias entre módulos están permitidas.
- Qué componentes compartidos puede utilizar.
- Qué responsabilidades no deben duplicarse.
- Cómo se relaciona cada módulo con los demás.

No debe convertirse en una copia de la arquitectura general ni contener la implementación completa de cada módulo.

#### `docs/architecture/architecture-decisions.md`

Registra las decisiones arquitectónicas relevantes que afectan al diseño o a la evolución del backend.

Cada decisión importante debe indicar, cuando corresponda:

- El contexto o problema.
- La decisión adoptada.
- Las alternativas consideradas, si fueron relevantes.
- Las consecuencias y limitaciones.
- El estado de la decisión: propuesta, aceptada, sustituida o rechazada.
- La fecha, si se conoce y aporta valor.

No registrar cada detalle de implementación como una decisión arquitectónica. Utilizar este documento para decisiones con consecuencias relevantes para la estructura, las dependencias o la evolución del sistema.

Cuando una decisión sea sustituida, conservar su historial y enlazar la decisión que la reemplaza en lugar de eliminar silenciosamente el registro anterior.

#### `docs/modules/`

Contiene la documentación específica de los módulos funcionales del backend.

Crear un documento cuando el módulo tenga suficiente complejidad, reglas de negocio o comportamiento que convenga explicar de forma independiente.

Como convención, utilizar el mismo nombre que el directorio del módulo en el código, por ejemplo:

- `docs/modules/appointments.md`
- `docs/modules/customers.md`
- `docs/modules/availability.md`

El nombre debe corresponder al módulo real. Los ejemplos no obligan a crear documentos para módulos que todavía no existen.

La documentación de cada módulo debe explicar su propósito, las reglas de negocio relevantes, sus responsabilidades, sus dependencias y sus particularidades de implementación cuando aporten valor.

No repetir en cada documento las reglas globales de arquitectura, HTTP, logging o convenciones. Enlazar las fuentes de verdad correspondientes.

#### `docs/integrations/`

Contiene documentación sobre integraciones con sistemas externos, como proveedores de mensajería, servicios de notificaciones, pasarelas de pago o proveedores de inteligencia artificial, únicamente cuando formen parte del proyecto.

La documentación de cada integración debe explicar, según corresponda:

- El propósito de la integración.
- El sistema externo involucrado.
- El módulo responsable de utilizarla.
- Los límites entre el backend y el proveedor.
- La configuración necesaria, mediante nombres de variables y referencias a los mecanismos de configuración.
- El flujo de comunicación.
- Los errores, limitaciones y mecanismos de recuperación relevantes.
- Los requisitos de seguridad.
- Las pruebas y los procedimientos de diagnóstico.

No incluir credenciales, tokens, contraseñas, claves privadas ni valores sensibles reales.

No crear documentos para integraciones hipotéticas que no estén implementadas o aprobadas. Si se documenta una integración futura, marcarla explícitamente como propuesta o planificada.

#### `docs/development/conventions.md`

Es la fuente de verdad para las convenciones generales de desarrollo que no estén definidas de forma más específica en otra skill o documento.

Puede incluir:

- Convenciones de nombres y estilo.
- Organización general del código.
- Criterios para introducir archivos y módulos.
- Uso de herramientas de desarrollo.
- Convenciones de pruebas.
- Reglas para actualizar la documentación.
- Procedimientos habituales de mantenimiento.
- Referencias a las convenciones especializadas.

No debe reproducir íntegramente las reglas arquitectónicas, el contrato HTTP o las reglas de logging. Cuando una convención pertenezca claramente a una de esas áreas, enlazar su fuente de verdad.

### 4.3. Relación entre el árbol de carpetas y el repositorio real

El árbol documentado es una referencia para comprender la estructura y decidir dónde ubicar componentes nuevos. No reemplaza la inspección del repositorio.

Antes de crear un archivo o directorio:

1. Consultar el árbol documentado.
2. Inspeccionar la estructura real del repositorio.
3. Revisar la documentación arquitectónica y las responsabilidades de los módulos.
4. Buscar si ya existe un archivo o componente que cumpla esa función.
5. Confirmar que la ubicación propuesta respeta las convenciones vigentes.
6. Crear únicamente los elementos necesarios para el cambio solicitado.
7. Actualizar el árbol y los documentos relacionados si el cambio modifica la estructura documentada.

Si el repositorio y la documentación difieren, comprobar cuál refleja el estado actual. No modificar el código automáticamente para ajustarlo a una representación desactualizada.

Si la diferencia revela que la arquitectura necesita cambiar, tratarlo como una decisión explícita y actualizar la documentación correspondiente.

### 4.4. Cómo representar componentes existentes, previstos y opcionales

No presentar como existente un archivo que únicamente se ha propuesto.

Cuando sea necesario mostrar componentes todavía no implementados, distinguir claramente entre:

- **Existente:** verificado en el repositorio.
- **Previsto:** aprobado como parte de la estructura objetivo, pero aún no implementado.
- **Opcional:** se crea únicamente si aparece una necesidad concreta.
- **Propuesto:** alternativa pendiente de evaluación o aprobación.

Los ejemplos de código y los árboles de referencia no deben interpretarse como una orden de crear todos los archivos mencionados.

No crear archivos vacíos ni directorios vacíos para completar visualmente un árbol.

### 4.5. Actualización obligatoria del árbol

Actualizar el árbol de `docs/architecture/backend-architecture.md` cuando un cambio aprobado o implementado afecte a la estructura que el árbol representa.

Esto incluye, entre otros casos:

- Crear, eliminar, mover o renombrar archivos o directorios relevantes.
- Incorporar o retirar un módulo.
- Introducir una nueva capa o un componente transversal.
- Cambiar la ubicación de routers, servicios, modelos, repositorios o schemas.
- Modificar la organización de la documentación.
- Cambiar la ubicación de componentes de configuración, persistencia, seguridad, logging o manejo de errores.

Los cambios internos que no afecten a la estructura documentada no requieren modificar el árbol.

Cuando corresponda, actualizar también las referencias a rutas de archivos en los documentos de arquitectura, módulos, integraciones y convenciones.

La actualización debe describir el estado real después del cambio, no mantener ubicaciones antiguas por inercia.

## 5. Documentación de la arquitectura general

La arquitectura general debe estar documentada en `docs/architecture/backend-architecture.md`.

El documento debe permitir comprender el sistema sin tener que deducir su diseño únicamente a partir del código.

Debe describir, según corresponda:

- El propósito del backend.
- El estilo arquitectónico adoptado.
- Las tecnologías principales.
- La organización de directorios y módulos.
- Las responsabilidades de las capas.
- Los límites entre la API, la lógica de negocio, la persistencia y los componentes compartidos.
- Los componentes transversales y su ubicación.
- El flujo general de ejecución.
- Las reglas de dependencia.
- Los enlaces a los documentos especializados.

La arquitectura documentada debe coincidir con las decisiones vigentes. No incluir capas, patrones o componentes por preferencia personal si no responden a una necesidad real del proyecto.

Las explicaciones de alto nivel deben permanecer concisas. Los detalles particulares de un módulo o una integración pertenecen a sus documentos específicos.

## 6. Documentación de las responsabilidades de los módulos

El archivo `docs/architecture/module-responsibilities.md` debe describir la distribución funcional del backend.

Para cada módulo existente, documentar según corresponda:

- Nombre y propósito.
- Responsabilidades principales.
- Funcionalidades que no le corresponden.
- Dependencias permitidas.
- Componentes compartidos utilizados.
- Relaciones relevantes con otros módulos.

La asignación de responsabilidades debe evitar:

- Duplicar reglas de negocio en varios módulos.
- Crear dependencias circulares.
- Convertir un módulo en propietario de funcionalidades que pertenecen a otro.
- Introducir dependencias innecesarias entre dominios.
- Crear módulos puramente organizativos que no aporten separación real.

Si cambia una responsabilidad, actualizar este documento y la documentación específica del módulo afectado cuando corresponda.

No documentar como implementada una separación que todavía no existe en el código.

## 7. Documentación de decisiones arquitectónicas

Registrar en `docs/architecture/architecture-decisions.md` las decisiones que tengan consecuencias importantes para el diseño o mantenimiento del backend.

Son ejemplos de decisiones que pueden justificar un registro:

- Adoptar o modificar el estilo arquitectónico.
- Cambiar los límites entre módulos.
- Introducir una nueva capa o mecanismo transversal.
- Cambiar una estrategia de persistencia.
- Adoptar un mecanismo de comunicación entre componentes.
- Modificar una convención estructural que afecte a varias partes del sistema.

No es necesario registrar cada decisión menor ni cada cambio rutinario.

Al registrar una decisión:

1. Explicar el problema que motivó el cambio.
2. Documentar la decisión adoptada.
3. Indicar las consecuencias relevantes.
4. Identificar las restricciones o compromisos asumidos.
5. Enlazar los documentos que deban actualizarse como consecuencia.

Si una decisión cambia, revisar sus efectos sobre la arquitectura, las responsabilidades de los módulos, el árbol de carpetas y las convenciones.

## 8. Documentación específica de módulos

Cada documento de `docs/modules/` debe explicar el módulo desde la perspectiva de su funcionalidad y su implementación real.

Utilizar, según la complejidad del módulo, una estructura como la siguiente:

1. Propósito.
2. Responsabilidades y límites.
3. Reglas de negocio relevantes.
4. Flujo principal de funcionamiento.
5. Endpoints o interfaces relevantes, cuando corresponda.
6. Dependencias internas y externas.
7. Persistencia y entidades principales, cuando corresponda.
8. Validaciones y errores específicos del módulo.
9. Pruebas relevantes.
10. Referencias a otros documentos.

No es obligatorio utilizar todos los apartados. Omitir los que no aporten valor.

No convertir la documentación en un inventario exhaustivo de cada clase, función o archivo. Describir los elementos cuya comprensión sea importante para desarrollar, operar o mantener el módulo.

Los detalles del contrato HTTP deben seguir la fuente de verdad de la **Skill 02 — Contrato HTTP y convenciones de endpoints**. Los detalles de logging y errores transversales deben seguir la fuente de verdad de la **Skill 03 — Logging, errores y trazabilidad**.

## 9. Documentación de integraciones externas

Cada integración relevante debe documentarse en `docs/integrations/` con suficiente información para entender su propósito y mantenerla de forma segura.

Identificar claramente:

- Qué responsabilidad del backend requiere la integración.
- Qué módulo la utiliza.
- Qué información intercambia.
- Cómo se configura.
- Qué errores externos pueden producirse.
- Qué ocurre cuando el proveedor no está disponible.
- Qué límites, cuotas o restricciones son relevantes.
- Cómo se prueba sin depender innecesariamente del servicio real.
- Qué precauciones de seguridad deben aplicarse.

Documentar los nombres de las variables de entorno y los mecanismos de configuración, no sus secretos reales.

Cuando una integración tenga un contrato propio justificado (por ejemplo, un webhook cuyo formato de respuesta exige el proveedor, según la sección 13 de la Skill 02), documentarlo como tal sin confundirlo con el contrato HTTP público del backend.

Actualizar el documento cuando cambien el proveedor, el mecanismo de autenticación, la configuración, el flujo de comunicación o el tratamiento de errores.

## 10. Convenciones generales de desarrollo

El archivo `docs/development/conventions.md` debe reunir las convenciones generales necesarias para mantener un estilo de desarrollo coherente.

Debe incluir únicamente convenciones vigentes y útiles para el proyecto.

Puede cubrir:

- Nombres de archivos, clases, funciones y variables.
- Organización del código.
- Criterios para crear módulos y componentes compartidos.
- Uso de herramientas de formato, análisis estático y pruebas.
- Organización de las pruebas.
- Gestión de configuración.
- Procedimientos de revisión.
- Reglas de actualización de la documentación.

Las convenciones deben ser compatibles con la arquitectura real y no deben imponer una estructura más compleja de la necesaria.

Cuando una regla pertenezca a una skill especializada, referenciarla en lugar de duplicarla.

## 11. Documentación de rutas y contratos HTTP

Esta skill no define el formato de las respuestas HTTP, la estructura de los schemas, los códigos de estado ni las convenciones de los endpoints.

Esas reglas corresponden a la **Skill 02 — Contrato HTTP y convenciones de endpoints**.

Cuando un documento de módulo necesite describir una API:

- Identificar los endpoints relevantes.
- Explicar su propósito y relación con la funcionalidad del módulo.
- Referenciar el contrato y las convenciones aplicables.
- Mantener los ejemplos coherentes con la implementación vigente.
- Actualizar la documentación cuando cambie un endpoint o su comportamiento.

No mantener una segunda definición independiente del contrato HTTP en los documentos de módulos.

El esquema OpenAPI generado por FastAPI a partir de las declaraciones de los endpoints es la descripción técnica del contrato (la Skill 02 exige que refleje el comportamiento real). Comprobar que los ejemplos y la documentación complementaria no lo contradigan.

## 12. Documentación de logging, errores y trazabilidad

Las reglas operativas de logging, errores y trazabilidad corresponden a la **Skill 03 — Logging, errores y trazabilidad**.

Esta skill de documentación establece dónde registrar y cómo mantener esa información, pero no vuelve a definir su comportamiento.

Cuando sea relevante para la arquitectura o un módulo, documentar:

- La ubicación de los componentes implicados.
- Su responsabilidad.
- La relación con otros componentes.
- Las referencias a las convenciones vigentes.
- Las particularidades propias de un módulo o integración.

No crear un mecanismo alternativo de logging, una estructura paralela de errores o una convención distinta de identificadores de trazabilidad por motivos exclusivamente documentales.

Si cambia la implementación de estos componentes, actualizar el árbol de carpetas cuando corresponda y revisar los documentos que describan su ubicación o responsabilidad.

## 13. Calidad, precisión y seguridad documental

Toda documentación debe cumplir los siguientes criterios:

### 13.1. Precisión

- Los nombres de archivos y directorios deben coincidir con los reales.
- Los ejemplos deben ser compatibles con las tecnologías y convenciones del proyecto.
- Las afirmaciones sobre comportamientos deben estar respaldadas por el código, las pruebas o una decisión aprobada.
- Los componentes previstos deben identificarse como tales.
- Las rutas mencionadas deben existir o estar claramente identificadas como propuestas.

### 13.2. Consistencia

- Utilizar los mismos nombres para módulos y componentes en todos los documentos.
- Evitar que varios documentos definan reglas incompatibles.
- Actualizar enlaces y referencias cuando cambien las rutas.
- Mantener el árbol general en su documento principal.
- Evitar copias completas del árbol en documentos secundarios.
- Conservar el historial de decisiones relevantes cuando una decisión sea sustituida.

### 13.3. Seguridad

No incluir en la documentación:

- Contraseñas o tokens reales.
- Claves privadas o credenciales.
- Datos personales reales que no sean necesarios.
- Contenido sensible de logs o entornos de producción.
- Valores reales de secretos almacenados en archivos de configuración.

Utilizar nombres de variables, ejemplos ficticios y valores de muestra seguros.

### 13.4. Legibilidad

- Utilizar títulos claros y jerarquía coherente.
- Mantener los párrafos enfocados en una idea.
- Preferir ejemplos breves y relevantes.
- Usar tablas cuando faciliten comparar responsabilidades.
- Evitar duplicaciones, explicaciones obvias y listas sin utilidad práctica.
- Enlazar documentos relacionados cuando el detalle pertenezca a otra fuente de verdad.

## 14. Procedimiento para crear o actualizar documentación

Ante una tarea que requiera documentación nueva o cambios documentales, seguir este procedimiento.

### Paso 1. Identificar el alcance

Determinar qué parte del sistema cambia y qué información debe comprender el lector.

No modificar documentos no relacionados solo para uniformar su redacción.

### Paso 2. Inspeccionar el repositorio

Comprobar:

- La estructura real de archivos y directorios.
- Los documentos existentes.
- El código relacionado con el cambio.
- Las referencias a los componentes afectados.
- Las pruebas que permitan verificar el comportamiento.

Si el repositorio no está disponible, no afirmar que se han inspeccionado archivos. Trabajar con la información proporcionada y señalar qué aspectos necesitan verificación.

### Paso 3. Consultar las fuentes de verdad

Identificar el documento principal correspondiente al tema:

- Arquitectura general: `docs/architecture/backend-architecture.md`.
- Responsabilidades de módulos: `docs/architecture/module-responsibilities.md`.
- Decisiones arquitectónicas: `docs/architecture/architecture-decisions.md`.
- Detalles de un módulo: `docs/modules/`.
- Integraciones externas: `docs/integrations/`.
- Convenciones generales: `docs/development/conventions.md`.

Aplicar también las skills especializadas (01, 02 y 03) cuando el cambio afecte a sus responsabilidades.

### Paso 4. Determinar qué documentos deben cambiar

Actualizar únicamente los documentos afectados por el cambio.

Revisar, según corresponda:

- Arquitectura.
- Responsabilidades de módulos.
- Decisiones arquitectónicas.
- Documentación de módulos.
- Documentación de integraciones.
- Convenciones de desarrollo.
- Árbol de carpetas y referencias a rutas.

No modificar todos los documentos de manera rutinaria si el cambio no los afecta.

### Paso 5. Comprobar el árbol de carpetas

Antes de proponer o documentar una nueva ubicación:

1. Verificar si el archivo o directorio existe.
2. Comprobar si ya existe un componente que cumpla la misma responsabilidad.
3. Consultar la arquitectura y las convenciones.
4. Determinar si la nueva ubicación es necesaria.
5. Evitar duplicar responsabilidades o crear estructuras paralelas.

Si el cambio altera la estructura documentada, actualizar el árbol general en `docs/architecture/backend-architecture.md` y las referencias específicas afectadas.

### Paso 6. Redactar con una única fuente de verdad

Actualizar el documento principal del tema y utilizar referencias desde los demás documentos.

No introducir nuevas convenciones ni decisiones como si estuvieran aprobadas sin la autorización correspondiente.

### Paso 7. Validar las referencias

Comprobar que:

- Las rutas documentadas son correctas.
- Los enlaces internos apuntan a documentos existentes.
- Los nombres coinciden con el código.
- Los ejemplos son coherentes con la implementación.
- No se han introducido contradicciones con otras skills.
- No se han incluido secretos ni información sensible.

### Paso 8. Revisar el impacto del cambio

Si el cambio afecta a la arquitectura o a las responsabilidades, revisar los documentos relacionados.

Si solo cambia un detalle local de un módulo, no actualizar documentos generales que sigan siendo correctos.

### Paso 9. Confirmar el resultado

Antes de dar por finalizado el trabajo, verificar que los documentos describen el estado resultante y que el árbol de carpetas está actualizado cuando corresponde.

Si algún aspecto no pudo comprobarse, dejarlo indicado en lugar de presentar una suposición como un hecho.

## 15. Cuándo crear un documento nuevo

Crear un documento nuevo únicamente cuando se cumpla alguna de estas condiciones:

- Existe una responsabilidad documental diferenciada.
- El contenido tiene suficiente complejidad para justificar un documento propio.
- El documento mejora de forma concreta la comprensión o el mantenimiento del sistema.
- La estructura acordada contempla esa ubicación y la necesidad está justificada.
- No existe ya otro documento que cubra el mismo propósito.

Antes de crearlo, comprobar si es suficiente ampliar un documento existente.

No crear un documento por cada archivo, clase, función o endpoint.

No crear directorios ni archivos vacíos para anticipar necesidades futuras.

No añadir documentos al árbol como si ya existieran cuando solo se está proponiendo su creación.

## 16. Cuándo actualizar, conservar o eliminar documentación

### Actualizar

Actualizar un documento cuando cambien los hechos que describe, las responsabilidades, las decisiones, las rutas, los flujos o las convenciones.

### Conservar

Conservar la documentación vigente que siga siendo correcta. No reescribir documentos completos por cambios menores que puedan resolverse de forma localizada.

### Eliminar

Eliminar documentación únicamente cuando esté obsoleta, duplicada o haya dejado de tener una finalidad válida.

Antes de eliminarla:

1. Comprobar si otros documentos la referencian.
2. Trasladar la información que siga siendo relevante a su fuente de verdad.
3. Corregir los enlaces afectados.
4. Actualizar el árbol de carpetas.
5. Conservar el historial de decisiones cuando corresponda.

No eliminar un registro histórico de decisiones solo porque haya sido sustituido.

## 17. Criterios de aceptación

Una tarea de documentación se considera completa cuando se cumplen los criterios aplicables:

- El contenido describe la implementación real o identifica claramente lo que está previsto y pendiente de confirmar.
- Se ha inspeccionado el repositorio cuando estaba disponible.
- Se ha utilizado la fuente de verdad adecuada para cada tema.
- No se han duplicado contratos, convenciones o responsabilidades ya definidos en otras skills.
- Los documentos afectados están actualizados.
- Las rutas, los nombres de archivos y los enlaces son correctos.
- El árbol de carpetas está actualizado si el cambio altera la estructura que representa.
- Los documentos relacionados mantienen la coherencia con el cambio.
- No se han creado archivos o directorios innecesarios o vacíos.
- No se han incluido secretos ni datos sensibles.
- Los ejemplos y las afirmaciones son verificables o están identificados como ilustrativos.
- Las decisiones no aprobadas están identificadas como propuestas y no como reglas vigentes.

No todos los cambios requieren modificar el árbol. Este criterio se aplica cuando el cambio afecta a la estructura representada.

## 18. Restricciones

Durante el trabajo documental:

- No inventar archivos, directorios, módulos, dependencias o comportamientos.
- No asumir que un elemento del árbol de referencia existe sin verificarlo.
- No crear todos los archivos mencionados en ejemplos.
- No reorganizar el repositorio para que coincida con un árbol documental desactualizado.
- No crear documentación duplicada para la misma responsabilidad.
- No introducir nuevas capas o patrones únicamente para hacer la documentación más uniforme.
- No modificar el contrato HTTP ni las convenciones de logging desde esta skill.
- No registrar secretos, credenciales ni información sensible.
- No eliminar decisiones históricas relevantes sin preservar su contexto.
- No declarar una tarea completamente validada cuando no se pudieron comprobar los aspectos necesarios.