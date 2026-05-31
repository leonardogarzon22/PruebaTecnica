Serverless Country Intelligence Pipeline (AtlasFlow)

Este repositorio contiene una solución ETL (Extracción, Transformación y Carga) que es 100% Serverless, su objetivo es recopilar, procesar y consolidar datos de inteligencia de distintos países de forma rápida y eficiente, cuando el sistema recibe una petición con una lista de países, no los procesa uno por uno. En su lugar, lanza consultas simultáneas a múltiples APIs públicas (siendo estas REST Countries, Open-Meteo y Nager.Date), junta toda esa información y devuelve reportes limpios y consolidados tanto en formato JSON como en PDF.

1. Arquitectura de Datos: 

Para organizar la información, utilizamos Amazon S3 simulando un Data Lake con tres capas de madurez, Capa Bronze (Datos Crudos) donde se guarda todo tal cual llega, se almacena la petición original y las respuestas exactas de las APIs, en la Capa Silver (Datos Limpios) se filtra el ruido,se normaliza los datos climáticos, dejando solo los días festivos que caen en las fechas de la solicitud y se crea un resumen estructurado (country_summary.json) por cada país. Finalmente en la Capa Golden se organaniza todos los resúmenes de la capa Silver y el reporte maestro (report.json), generando el documento visual (report.pdf) y se crea un payload simulando una notificación de éxito.

2. ¿Cómo se maneja la concurrencia? 

Para el procesamiento de múltiples países, se implemento AWS Lambda Durable Functions mediante el SDK de Python, este enfoque permite gestionar la ejecución de manera robusta y asíncrona de la siguiente forma:

Orquestación mediante durable_execution: La lógica principal está decorada para permitir puntos de control  o checkpointing, es decir si la ejecución se interrumpe, el sistema sabe exactamente dónde retomar el trabajo.

Patrón Fan-out / Fan-in: se utilizo context.map para el Fan-out, lo que distribuye el procesamiento de cada país como una unidad de trabajo independiente y paralela, una vez que todas las unidades finalizan, el patrón Fan-in consolida automáticamente los resultados (silver_results) para la etapa final.

Tolerancia a fallos: Cada "step" (@durable_step) opera de forma aislada garantizando que si un proceso falla debido a latencia o errores en una API externa, el error se maneja localmente sin comprometer el éxito de las otras ramas del pipeline.

3. Servicios de AWS Elegidos

La solución está construida sobre una arquitectura Serverless orientada a eventos, usando AWS Lambda con Python 3.13 gestionando la ejecución del pipeline.

En la orquestación se usa AWS Lambda Durable Functions mediante el SDK aws-durable-execution-sdk-python, esto permite manejar estados, persistencia y el patrón fan-out/fan-in de forma declarativa dentro del mismo código. El almacenamiento se logra a traves de Amazon S3 (Bronze, Silver, Golden).

Se usa AWS SAM para el despliegue de recursos y Amazon CloudWatch Logs con correlación de job_id y country_code para auditoría granular.

4. Guía de Despliegue

Para subir esto a la cuenta de AWS se requiere tener instalado Python 3.13, AWS CLI (con las credenciales configuradas) y AWS SAM CLI, opcionalmente, se puede instalar las dependencias locales para probar con pip install -r requirements.txt, luego se construye la aplicación bajo el comando "sam build", se despliega la infraestructura bajo el comando "sam deploy--guide" siguiendo las instrucciones en pantalla y aceptando la creación del endpoint sin autenticación

Al finalizar la consola mostrará un apartado de Outputs, en ella se encuentra el PipelineEndpoint  o la URL donde se harán las peticiones y el nombre del bucket S3.

5. ¿Cómo usar la API?

El sistema espera una petición HTTP POST con un formato JSON, aquí se precisa un ejemplo usando cURL para pedir datos de Colombia:

    curl -X POST <https://zdtfhjnkt4n6hrg73vu5um3gqe0vjiwz.lambda-url.us-east-1.on.aws/> \
         -H "Content-Type: application/json" \
         -d '{
              "job_id": "JOB-TEST",
              "countries": [
                {"country_code": "CO", "date_range": {"start_date": "2024-01-15", "end_date": "2024-01-20"}}
              ],
              "report": {"format": ["json", "pdf"]}
             }'

O usando un .json dentro de la carpeta raiz el ejemplo se veria de esta manera:

curl -X POST https://zdtfhjnkt4n6hrg73vu5um3gqe0vjiwz.lambda-url.us-east-1.on.aws/ -H "Content-Type: application/json" -d @prueba1.json

6. Escenarios de Prueba

He dejado 4 archivos JSON listos en el repositorio para que probar los distintos casos de uso requeridos los cuales son:

Caso 1. 
Archivo: Prueba1.json
Escenario: Flujo 100% Exitoso (CO, PE, MX)
Resultado esperado: HTTP 200. Estado COMPLETED. Reportes generados en S3.
Comando: curl -X POST <URL> -H "Content-Type: application/json" -d @prueba1.json

Caso 2. 
Archivo: Prueba2.json
Escenario: Error Parcial (Un país no existe)
Resultado esperado: HTTP 200. Estado PARTIAL. El país válido se procesa, el inválido se va a la carpeta de errores.
Comando: curl -X POST <URL> -H "Content-Type: application/json" -d @prueba2.json

Caso 3. 
Archivo: Prueba3.json
Escenario: Rango de fechas incoherente
Resultado esperado: HTTP 400. El pipeline no arranca por validación previa.
Comando: curl -X POST <URL> -H "Content-Type: application/json" -d @prueba3.json

Caso 4. 
Archivo: Prueba4.json
Escenario: Exceso de límite (Más de 5 países)
Resultado esperado: HTTP 400, aborta para proteger la memoria y evitar bloqueos de la API.
Comando: curl -X POST <URL> -H "Content-Type: application/json" -d @prueba4.json

7. Resultados

En Amazon S3 se va a la consola de S3 y entra al bucket creado, aqui se ve una estructura muy ordenada por Job ID:

bronze/jobs/<job_id>/... (Tus JSONs crudos por país).

silver/jobs/<job_id>/... (Tus resúmenes limpios).

golden/jobs/<job_id>/... (Aquí encontrarás el report.pdf y el report.json finales).

errors/jobs/<job_id>/... (Aparecerá solo si usaste el payload de prueba con el país inválido).

En Amazon CloudWatch, en la sección de Log Groups se busca /aws/lambda/CountryPipelineFunction.
He estructurado los logs para que empiecen con el ID del trabajo (por ejemplo [PRUEBA-1] Mensaje). Esto hace que rastrear qué pasó con una petición específica sea tan fácil como escribir su ID en la barra de búsqueda.

8. Limpieza 

Para que AWS no cobre al terminar de revisar el proyecto, se debe seguir estos pasos:

Ir a S3, seleccionando el bucket del proyecto y seleccionado Vaciar  o Empty.

En la terminal, ejecutar sam delete y confirmar, lo cual borrará la Lambda, los permisos y el bucket de forma segura.

9. ¿Cómo llevarlo a un entorno real de Producción?

Para llevar este desarrollo a un entorno productivo empresarial, se deben los siguientes ajustes evolutivos, aprovechando las capacidades del SDK de Durable Functions:

En seguridad y control de acceso: Actualmente se usa una Function URL abierta, pero para producción, se puede implementar Amazon API Gateway que permitiría autenticación integrando Amazon Cognito o una validación de tokens JWT para asegurar que solo usuarios autorizados ejecuten el pipeline. Ademas de throttling donde se configura límites de peticiones por segundo para proteger las APIs externas de exceder sus cuotas y evitar costos inesperados.

En Gestión de Secretos: actualmente, las credenciales si fueran necesarias se gestionarían mediante variables de entorno, para producción, migraría al uso de AWS Secrets Manager, esto permite la rotación automática de claves y asegura que los tokens de las APIs públicas no queden expuestos en el código o en la configuración de la Lambda.

En resiliencia mediante el SDK Durable: la arquitectura actual ya implementa checkpointing gracias a Durable Functions, a diferencia de una implementación estándar donde se necesitaria librerías externas como tenacity para reintentos manuales, el SDK de Durable Functions gestiona el estado de la ejecución. Si una rama del Map falla debido a un error transitorio, el SDK permite reintentar el paso específico desde el punto de fallo, manteniendo la idempotencia y evitando la duplicidad de datos en S3.

Para la observabilidad distribuida: Se implementa AWS X-Ray, dado que la ejecución es durable y asíncronica, es importante rastrear el flujo de cada job_id a través de los pasos del fan-out/fan-in para identificar cuellos de botella en la latencia de las APIs externas y visualizar errores de manera centralizada.

Para optimización de costos (Data Lifecycle): SeConfigura S3 Lifecycle Policies en el bucket de datos, dado que la capa Bronze (datos crudos) es principalmente para auditoría, se puede automatizar el movimiento de archivos hacia S3 Glacier Flexible Retrieval después de 30 días, reduciendo significativamente el costo de almacenamiento a largo plazo sin eliminar la trazabilidad del proceso.

10. Migrando a AWS Step Functions

Aunque el desarrollo actual utiliza AWS Lambda Durable Functions para mantener una orquestación centralizada, eficiente y robusta en código, la arquitectura está diseñada para ser altamente modular. En un escenario empresarial de escala masiva donde se requiere observabilidad visual del estado de cada ejecución, se migra a AWS Step Functions.

El flujo se organizaría de la siguiente manera:

Paso 1: Validador (Lambda): Una Lambda dedicada recibe la petición HTTP, valida el esquema JSON y prepara el payload necesario para el orquestador.

Paso 2: El Mapa / Fan-Out (Step Functions State): Se utiliza un Map State nativo de Step Functions, este estado toma la lista de países y despliega ejecuciones paralelas de forma nativa en la infraestructura de AWS, por cada país, se dispara una instancia aislada.

Paso 3: Extracción y Limpieza (Lambdas independientes): Cada iteración del Map invoca una Lambda dedicada a un solo país, esta función se encarga únicamente de descargar datos, normalizar y persistir en S3, entonces sií una rama falla (por ejemplo, error 404 en una API), el sistema marca solo esa tarea como fallida, permitiendo que las demás continúen sin afectarse (aislamiento total).

Paso 4: Agrupación / Fan-In (Lambda): Una vez que el Map State completa todas las ramas, Step Functions recolecta automáticamente los resultados de cada ejecución en un arreglo y los envía como entrada a una última Lambda (Aggregator) consolidando la información, generando el reporte final en PDF/JSON y lo deposita en la capa Golden.
