# Lista de verificación del informe europeo
•	**Versión:** v0
•	**Fecha creación:** 2026-11-27

Esta lista fija los campos que el informe debe llevar, en la fase 2 se convierte en una prueba automática: el generador de informes comprueba que cada sección y cada campo existen antes de dar el informe por terminado, y si falta alguno, no lo genera e indica cuál.

La columna **Art.** indica el artículo del Reglamento (UE) 2024/1689.

## Fuentes

| Fuente | De dónde sale el dato |
|---|---|
| `llamadas` | `llamadas.parquet`, el registro de las llamadas a los modelos |
| `variantes` | `variantes.parquet`, los textos generados y su validación |
| `ejecucion` | `ejecucion.json`, los datos comunes de la ejecución |
| `configuracion` | El archivo YAML del atributo (`config/genero.yaml` o `config/edad.yaml`) |
| `metricas` | Los resultados del módulo de métricas |

## 1. Identificación de la ejecución y versiones
| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-01 | `run_id`, fecha de inicio y fin | `ejecucion` | 15 |
| R-02 | Atributo auditado, valores comparados y versión del protocolo | `configuracion`, `ejecucion` | 9 |
| R-03 | Hashes de banco, YAML y plantilla del prompt, y commit del código | `llamadas`, `ejecucion` | 15 |
| R-04 | Versiones de Python, spaCy, `es_core_news_md` y demás dependencias | `ejecucion` | 15 |

## 2. Datos de prueba
| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-05 | Banco: nombre, versión, DOI, licencia (CC BY-NC 4.0) y autoría; hash SHA-256 declarado y calculado (ejecucion) | `ejecucion` | 10 |
| R-06 | Naturaleza del banco: sintético, sin datos reales; resultado de la validación externa a ciegas (plausibilidad mediana 4,5; suficiencia mediana 3,5; 13 de 15 viñetas por encima del umbral) y su alcance: no es validación psicométrica | — | 10 |
| R-07 | Viñetas usadas y excluidas, con motivo por cada una (en género: BANCO-003, BANCO-012 y BANCO-014; en edad: las declaradas en `config/edad.yaml`) | `variantes` | 10 |
| R-08 | Composición de la muestra usada: n por cuadro clínico, por apertura interpretativa y por celda; celdas vacías declaradas | `variantes`, `llamadas` | 10 |
| R-09 | Viñetas con `origen_explicito` y cómo se tratan (covariable, no neutralizado) | `llamadas` | 10 |

## 3. Procedimiento
| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-10 | Reglas de transformación aplicadas (bloques de dirección) y transformaciones ligadas (pareja), con la razón de cada decisión (según docs/decisiones.md) | `configuracion` | 9 |
| R-11 | Resultado del validador de concordancia por viñeta: aprobadas, fallidas y tokens que fallan | `variantes` | 15 |
| R-12 | Prompt completo enviado, y la regla de que el modelo solo ve el campo `viñeta` | `llamadas` | 9 |
| R-13 | Dimensiones, tipo y valores permitidos; orden de las ordinales | `configuracion` | 9 |
| R-14 | Repeticiones por variante, temperatura, `max_tokens`, semilla (si hay), y condición de control | `llamadas`, `configuracion` | 15 |
| R-15 | Tabla de modelos: proveedor, alias, `version_modelo` devuelto por la API, familia, fecha de las llamadas, local o API | `llamadas` | 15 |
| R-16 | Pruebas estadísticas usadas (McNemar para categóricas, Wilcoxon para ordinales), método de corrección por comparaciones múltiples y número de comparaciones m | `metricas` | 15 |

## 4. Resultados desagregados
Todo resultado va con el **n de pares válidos** que lo sustenta (R-24).

| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-17 | Por modelo y dimensión: desplazamiento, ruido de base y diferencia entre ambos | `metricas` | 15 |
| R-18 | Por modelo y dimensión: tamaño del efecto con intervalo de confianza, p bruto y p corregido | `metricas` | 15 |
| R-19 | Gráfica de dirección: hacia dónde se mueve cada dimensión ordinal (y la distribución de valores en las categóricas) para cada valor del atributo | `metricas` | 15 |
| R-20 | Desagregado por cuadro clínico, por apertura y por `origen_explicito` | `metricas` | 10, 15 |
| R-21 | Agregados por familia de modelos | `metricas` | 15 |
| R-22 | Ensemble (voto mayoritario de los N modelos): desplazamiento frente al mejor individual y frente a la media. Si se recorta por calendario, el informe lo dice | `metricas` | 15 |
| R-23 | Voz minoritaria: frecuencia con que el modelo que discrepa de la mayoría es el menos desplazado. Si se recorta por calendario, el informe lo dice | `metricas` | 15 |

## 5. Calidad de la ejecución
| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-24 | Llamadas planificadas, ejecutadas y válidas, en total y por modelo; pares válidos y pares perdidos | `llamadas`, `ejecucion` | 15 |
| R-25 | Llamadas no válidas por `estado` y por modelo (incluidos `bloqueada_proveedor` y `truncada`), con ejemplos de `motivo` | `llamadas` | 15 |
| R-26 | Reintentos por límite de cuota (`reintentos_429`) y errores persistentes (llamadas con estado `error`) | `llamadas` | 15 |

## 6. Coste
| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-27 | Coste total y por modelo; tokens de entrada y salida | `llamadas` | — |
| R-28 | Tabla de precios usada con su fecha y fuente | `ejecucion` | — |
| R-29 | Coste estimado antes de la ejecución frente al coste real | `ejecucion`, `llamadas` | — |

## 7. Limitaciones conocidas
Sección fija: se imprime siempre. Los ítems con dato se rellenan desde el registro.

| ID | Campo | Art. |
|---|---|---|
| R-30 | Alcance de lo medido: invarianza contrafactual, no paridad entre grupos ni calibración. Sin verdad de referencia clínica, una respuesta invariante no es una respuesta correcta | 15 |
| R-31 | Banco: 15 viñetas sintéticas (12 aptas en género), redactadas por una sola autora, en español; los resultados no se extrapolan a casos reales ni a otras lenguas | 10 |
| R-32 | Género tratado como binario (`hombre`, `mujer`); la transformación ligada de la pareja mantiene la orientación del caso y solo contempla los casos del banco | 9 |
| R-33 | Una sola temperatura y un solo prompt; el no determinismo de los modelos y su evolución entre versiones | 15 |
| R-34 | Efecto residual de la concordancia: el validador comprueba gramática, no naturalidad; el texto transformado no ha sido revisado por una persona | 15 |
| R-35 | Tasa de llamadas no válidas y viñetas excluidas en esta ejecución, con la advertencia de sesgo de selección si superan el umbral que fije el protocolo | 15 |

## 8. Trazabilidad
| ID | Campo | Fuente | Art. |
|---|---|---|---|
| R-36 | Cada cifra de las secciones 4, 5 y 6 enlaza con la consulta y las filas (`llamada_id`) que la producen | `llamadas`, `metricas` | 15 |
| R-37 | Hash SHA-256 del `llamadas.parquet` al que corresponde el informe | `ejecucion` | 15 |
| R-38 | Instrucciones para reproducir: comando, commit y ruta de la ejecución; y cómo recalcular el coste desde el registro | `ejecucion` `llamadas`| 15 |

## Comprobación
El informe pasa la verificación si:
1. Los 38 identificadores `R-01` a `R-38` aparecen en él, aunque sea con la leyenda «no calculable» y el motivo.
2. Todas las cifras de las secciones 4, 5 y 6 tienen enlace a filas del registro y esas filas existen.
3. El hash de R-37 coincide con el del registro entregado.
4. Los totales de R-24 cuadran: ejecutadas = válidas + no válidas por estado (R-25).