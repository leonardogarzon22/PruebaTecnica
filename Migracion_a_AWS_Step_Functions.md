Esta sección describe cómo migrar la solución basada en el SDK de Ejecución Duradera hacia una arquitectura nativa con AWS Step Functions, en este modelo, el archivo handler.py se desacopla por completo, delegando la orquestación al motor de AWS mediante Amazon States Language (ASL) y transformando los pasos lógicos en Lambdas independientes y especializadas.

1. Desacoplamiento de Componentes y Mapeo de Lambdas

La lógica central se divide en tres funciones AWS Lambda independientes, lo que elimina las dependencias en tiempo de ejecución y permite escalar cada componente por separado:

Lambda de Entrada (api_starter_handler): Esta se mantiene como una función Lambda independiente conectada a API Gateway, la cual realiza las validaciones iniciales de negocio como límite de 5 países y coherencia de fechas, en lugar de invocar otra Lambda con boto3, ejecuta la acción client.start_execution() de Step Functions para iniciar la máquina de estados, retornando de inmediato el identificador del flujo (executionArn).

Lambda de Procesamiento Individual (process_country_lambda): Esta reemplaza al decorador @durable_step de la función process_country_step, sería una Lambda aislada que recibe únicamente los datos de un solo país, realiza las peticiones a las APIs externas, interactúa de forma aislada con S3 para las capas Bronze y Silver, y retorna el estado final.

Lambda de Consolidación y Reportes (generate_reports_lambda): Esta reemplaza la lógica final de la capa Golden que estaba al final de durable_pipeline, esta recibe un arreglo unificado con los resultados de todos los países generando el JSON consolidado, procesando el PDF y escribe el payload de notificación final en S3.

2. Descripción del Flujo y Estados de la Máquina de Estados (ASL)

La orquestación de control pasa de Python al servicio administrado de AWS Step Functions como se muestra acontinuacion:

Estado Inicial (Task State - Validación): Aqui se recibe el payload del evento y prepara el arreglo estructurado de países 

Estado Intermedio (Map State - Concurrencia): En este se toma la lista de países provista en el JSON de entrada y configura un bucle de ejecución paralela.

Estado de Tarea Interno (Task State - Worker): Dentro del Map State, se invoca de manera síncronica a la Lambda process_country_lambda para cada elemento de la lista.

Estado Final de Agregación (Task State - Golden): Aqui se recibe el arreglo unificado de salida del Map State e invoca a generate_reports_lambda.

3. Implementación del Patrón Fan-Out / Fan-In


                   [Inicio de Ejecución]

                            │
                            ▼
                ┌───────────────────────┐
                │         Map State     │  < FAN-OUT
                └───────────┬───────────┘
                            │
         ┌──────────────────┼──────────────────┐
         ▼                  ▼                  ▼
  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
  │ Task State  │    │ Task State  │    │ Task State  │  <-- Ejecución Paralela
  │  (País 1)   │    │  (País 2)   │    │  (País N)   │
  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘
         │                  │                  │
         └──────────────────┼──────────────────┘
                            │
                            ▼
                ┌───────────────────────┐
                │ Consolidación Nativa  │  <-- FAN-IN
                └───────────┬───────────┘
                            │
                            ▼
                ┌───────────────────────┐
                │   Task State (Golden) │  <-- Lambda de Reportes (JSON / PDF)
                └───────────────────────┘
                            │
                            ▼

                     [Fin del Flujo]

El Map State nativo de Step Functions recibe la lista de países ($.countries), de forma automática AWS se encarga de clonar el estado de ejecución y disparar de forma concurrente tantas instancias de process_country_lambda como países existan en la petición, aislando los entornos y los recursos de cómputo de cada rama. Entoces cada rama del Map State implementa un bloque de control de excepciones nativo mediante la propiedad Catch de ASL, así si ocurre un fallo con las APIs externas en la Lambda de un país, el estado captura la excepción (States.ALL), escribe el registro de error en la zona Silver/Error de S3 y devuelve un JSON estructurado con el estado de fallo sin interrumpir la ejecución de las ramas paralelas de los demás países.

En cuanto al Fan-In Step Functions actúa como un sincronizador inteligente, el cual detiene la progresión del flujo general y espera a que la totalidad de las ejecuciones del Map State terminen,una vez completadas, el motor recopila automáticamente los diccionarios devueltos por cada Lambda individual y los empaqueta en un único arreglo estructurado en formato JSON y se lo entrega como parámetro de entrada a la Lambda final generate_reports_lambda para consolidar la información en la capa Golden.                     