INICIO PIPELINE_STEP_FUNCTIONS
    
    LEER evento_http
    LEER job_id
    LEER lista_paises

    SI job_id ES NULO O lista_paises ES NULO ENTONCES
        IMPRIMIR "Error: Los campos 'job_id' y 'countries' son requeridos"
        TERMINAR PIPELINE CON ERROR
    FIN_SI

    SI LONGITUD(lista_paises) > 5 ENTONCES
        IMPRIMIR "Error: Límite excedido. El pipeline permite un máximo de 5 países"
        TERMINAR PIPELINE CON ERROR
    FIN_SI

    PARA_CADA pais EN lista_paises
        SI pais.fecha_inicio > pais.fecha_fin ENTONCES
            IMPRIMIR "Error: Rango de fechas inválido"
            TERMINAR PIPELINE CON ERROR
        FIN_SI
    FIN_PARA

    GUARDAR evento_http EN_CAPA "Bronze"


    INICIO_ESTADO_MAP_PARALELO
        PARA_CADA pais EN lista_paises
            
            LEER codigo_pais
            LEER rango_fechas

            OBTENER datos_base_pais DESDE API REST Countries
            OBTENER datos_clima DESDE API Open-Meteo
            OBTENER datos_feriados DESDE API Nager.Date

            SI error_en_datos_base_pais ENTONCES
                GUARDAR error EN_CAPA "Error"
                RETORNAR payload_error
            SINO
                GUARDAR datos_crudos_apis EN_CAPA "Bronze"
                TRANSFORMAR_Y_FORMATEAR datos_crudos
                GUARDAR datos_procesados EN_CAPA "Silver"
                RETORNAR datos_procesados
            FIN_SI

        FIN_PARA
    FIN_ESTADO_MAP_PARALELO

    LEER arreglo_resultados_silver // Input proveniente del Fan-In de Step Functions
    
    GENERAR reporte_final_json
    GUARDAR reporte_final_json EN_CAPA "Golden"

    SI configuracion_reporte INCLUYE "pdf" ENTONCES
        GENERAR reporte_pdf_bytes
        GUARDAR reporte_pdf_bytes EN_CAPA "Golden"
    FIN_SI

    CREAR payload_notificacion
    GUARDAR payload_notificacion EN_CAPA "Golden"

    IMPRIMIR "Pipeline completado"
    RETORNAR payload_notificacion

FIN PIPELINE_STEP_FUNCTIONS