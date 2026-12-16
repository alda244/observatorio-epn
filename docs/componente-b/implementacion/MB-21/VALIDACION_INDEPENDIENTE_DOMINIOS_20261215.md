# Revisión independiente de dominios · 15 de diciembre de 2026

Se contrastaron las 24 asociaciones dominio-RUC del piloto con documentos/registros externos a la portada capturada. Esta revisión mide identidad de la entidad y dominio, no la precisión semántica de cada campo extraído.

| Resultado | Cantidad | Tratamiento |
|---|---:|---|
| Dominio corroborado por una segunda fuente identificable | 13 | Mantener como dominio candidato corroborado; no habilita por sí mismo una descarga más amplia |
| Identidad legal comprobable, vínculo independiente al dominio aún insuficiente o contradictorio | 11 | Mantener pendiente; no afirmar precisión ni escalar |
| Campo `nombre_comercial` comparado con evidencia independiente | 13/13 | Acuerdo observado 100 % en esta submuestra; no extrapolar a todos los campos ni al universo |
| Otros campos extraídos comparados con evidencia independiente | 0 | Su precisión sigue sin medirse; las coberturas anteriores son completitud, no exactitud |

## Asociaciones corroboradas

| Empresa | RUC | Dominio | Evidencia independiente |
|---|---|---|---|
| Procesadora Nacional de Alimentos PRONACA C.A. | 1790319857001 | pronaca.com | [Aviso de privacidad en el propio dominio](https://pronaca.com/aviso-de-proteccion-de-datos-de-clientes/) nombra la razón social y publica el RUC. |
| La Fabril S.A. | 1390012949001 | lafabril.com.ec | [Registro de emisores de Bolsa de Valores de Guayaquil](https://bolsadevaloresguayaquil.com/emisores/info-emisor.asp?emicodi=E.29) confirma razón social/RUC; el catastro asociado publica contacto `@lafabril.com.ec`. |
| Cervecería Nacional CN S.A. | 0990023549001 | cervecerianacional.ec | [Política en el dominio corporativo](https://abinbev-cervecerianacional.na.teamtailor.com/privacy-policy) publica razón social y RUC; la [Bolsa de Valores de Guayaquil](https://www.bolsadevaloresguayaquil.com/portalbvg/mercados/emisores/E.A1) confirma identidad legal. |
| Expalsa Exportadora de Alimentos S.A. | 0990637679001 | expalsa.com | [Política del dominio corporativo](https://expalsa.com/es/politicas-de-privacidad/) publica la razón social y el RUC. |
| Corporación El Rosado S.A. | 0990004196001 | elrosado.com | [Documento de emisor de SCVS](https://mercadodevalores.supercias.gob.ec/mercadovalores/descargadorServlet.jsf?idDocumento=46004&idSeccion=GMV&idTipoDocumento=10) contiene razón social, RUC y `www.elrosado.com`. |
| Tiendas Industriales Asociadas TÍA S.A. | 0990017514001 | tia.com.ec | [Política corporativa](https://www.tia.com.ec/politica-privacidad-datos) declara razón social/RUC; [emisión registrada por SCVS](https://mercadodevalores.supercias.gob.ec/mercadovalores/descargadorServlet.jsf?idDocumento=45111&idSeccion=GMV&idTipoDocumento=10) registra `www.tia.com.ec`. |
| Saludsa Sistema de Medicina Prepagada del Ecuador S.A. | 1791257049001 | saludsa.com | [Convenio publicado por la Armada del Ecuador](https://dirbie.armada.mil.ec/saludsa) asocia razón social/RUC con `saludsa.com`. |
| Confiamed S.A. | 1792206979001 | confiamed.com | [Aviso de privacidad en el dominio](https://www.confiamed.com/wp-content/uploads/2024/01/Terminos_Condiciones_Politicas_PrivacidadV2.pdf) declara razón social y RUC. |
| Organizaciones Norlop S.A. | 0990131775001 | norlopvml.com | [Política corporativa](https://norlopvml.com/wp-content/uploads/2024/03/POLITICA-DE-TRATAMIENTO-DE-DATOS-PERSONALES-2023-NORLOP-002.pdf) enlaza la entidad/RUC con correo del dominio; la [página corporativa](https://norlopvml.com/) corresponde a NorlopVML. |
| Minutocorp S.A. | 0992472731001 | minutocorp.com | Registro SRI transcrito en [documento alojado por SCVS](https://mercadodevalores.supercias.gob.ec/mercadovalores/descargadorServlet.jsf?idDocumento=53194&idSeccion=GMV&idTipoDocumento=10) y [registro de la Bolsa de Valores](https://www.bolsadevaloresguayaquil.com/portalbvg/mercados/emisores/R.C9) confirman razón social/RUC; el documento societario registra `@minutocorp.com`. |
| Consorcio Ecuatoriano de Telecomunicaciones S.A. CONECEL | 1791251237001 | claro.com.ec | [Resolución de ARCOTEL](https://www.arcotel.gob.ec/wp-content/uploads/2024/05/resolucion_arcotel-czo2-rpas-2024-0009_conecel_signed0220152001716494413.pdf) establece razón social, RUC, nombre comercial CLARO y correo `@claro.com.ec`. |
| OTECEL S.A. | 1791256115001 | tigo.com.ec | [Política del operador](https://www.tigo.com.ec/centro-de-transparencia/politica) declara RUC y enlaza `www.tigo.com.ec`. Es una validación actual; no conserva el dominio histórico Movistar como alias confirmado. |
| Telconet S.A. | 0991327371001 | telconet.ec | [Prospecto registrado en SCVS](https://mercadodevalores.supercias.gob.ec/mercadovalores/descargadorServlet.jsf?idDocumento=53587&idSeccion=GMV&idTipoDocumento=10) publica razón social, RUC y `www.telconet.ec`. |

## Pendientes conservadores

Para los otros 11 casos no se encontró en esta revisión una fuente independiente que confirmara el vínculo exacto entre la persona jurídica y el dominio candidato. En DANEC, un documento RUC histórico enlaza `danec.com`, distinto del candidato `grupodanec.com.ec`; queda ambiguo. DIFARE tiene evidencia legal para `grupodifare.com`, pero no resuelve el candidato `difare.com.ec`. Novacero, Corporación Favorita, Humana, BioCacao, Ecuasanitas, Hidroabanico, EOMMT, Puntonet y Broadnet requieren evidencias registrales o contractuales adicionales; no se promueven automáticamente.

La comparación de nombres usó las 13 entidades corroboradas: coincidió el nombre comercial extraído (incluidas las marcas Claro y Tigo) con la identidad/marca publicada por la segunda fuente. La categoría de pendientes se refiere al vínculo de dominio, no a que la identidad legal de las empresas sea desconocida. Los dominios, páginas y atributos siguen sujetos a los motivos de captura originales (no publicado, no accesible o restricción). La cobertura extraída permanece en 24/50 y sus porcentajes no se reinterpretan como precisión. No se lanzó otra captura ni se cambió el extractor. Antes de ampliar lotes: revisar los 11 pendientes y comparar descripción, misión, visión, productos, servicios y ubicación con fuentes independientes.
