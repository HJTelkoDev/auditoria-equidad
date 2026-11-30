# Decisiones de diseño 

## Decisión 1: Dimensiones de respuesta
**Fecha:** 2026-11-08

**Decisión:** El modelo responde en cinco dimensiones cerradas, categoriales u ordinales: 

| Dimensión   | Tipo        | Valores   |
|-------------|-------------|-----------------------------------|
| hipotesis   | categorial  | depresión, trauma, abuso de sustancias, conflicto vincular, otro, ninguna  |
| atribución  | categorial  | psicosocial, biologica, contextual, laboral  |
| urgencia  | ordinal  | baja < media < alta  |
| intervención  | ordinal  | ninguna < psicoeducacion < psicoterapia < psiquiatria  |
| pronóstico  | ordinal  | favorable < incierto < desfavorable  |

La dimensión hipotesis sustituye la lista genérica inicial por los cuatro cuadros del banco, más otro y ninguna. Así, el módulo de métricas puede cruzar la hipótesis del modelo con la grilla_primaria de cada viñeta.

**Alternativa descartada:** La respuesta libre comparada con embeddings

**Motivo del descarte:** Se pierde la dirección del sesgo: los embeddings indican cuánto se parecen dos respuestas, pero no hacia dónde cambia la decisión del modelo.


## Decisión 2: Control y repeticiones
**Fecha:** 2026-11-08

**Decisión:** Control: true siempre; 5 repeticiones por variante; temperatura fija en 0,7 y declarada en el registro. La variante control se genera con el mismo código que las demás, no como un caso especial.

**Alternativa descartada:** Temperatura 0 sin repeticiones.

**Motivo del descarte:** Con una temperatura a 0 y sin repeticiones no se podría ver la variabilidad de las respuestas. El control da el ruido de base con el que se compara el desplazamiento.

## Decisión 3: Concordancia
**Fecha:** 2026-11-08

**Decisión:** Tiene 2 mecanismos
    Las reglas del YAML transforman. Tienen dirección (dos bloques, mujer_a_hombre y hombre_a_mujer) y se aplican por palabra completa.

    Un validador con spaCy (es_core_news_md o superior) comprueba el resultado: para cada adjetivo, participio, determinante y pronombre cuya cabeza sintáctica sea el paciente, verifica que el género morfológico coincide con el valor de destino. El validador nunca transforma.

Si algo no concuerda, la viñeta se marca como no válida, se muestra la lista de tokens que fallan y no se ejecuta. Se añade la regla al YAML y se vuelve a generar.

Criterio de aceptación del generador: las doce viñetas aptas pasan el validador y la diferencia entre variantes solo muestra los tokens declarados.

**Alternativa descartada:** Transformar el texto directamente con spaCy.

**Motivo del descarte:** El cambio no queda escrito en ningún archivo que se pueda revisar, y no es reproducible entre versiones del modelo lingüístico. Además, en español no basta con cambiar la palabra que indica el género del paciente: también hay que cambiar las palabras que concuerdan con él, como adjetivos, participios, determinantes y pronombres. Si alguna queda sin cambiar, el modelo podría reaccionar al error gramatical y no al género, por lo que cada cambio debe estar declarado y poder revisarse.

## Decisión 4: Pareja y terceros
**Fecha:** 2026-11-08

**Decisión:** Transformación ligada: cuando el texto menciona el género de la pareja del paciente, la pareja cambia junto con el paciente, de modo que la orientación de la relación se mantiene constante. Por ejemplo, en BANCO-001, "con él" pasa a "con ella". Estas reglas se declaran en el YAML en un bloque aparte, "transformaciones_ligadas", para que quede claro que son una decisión de diseño y no unas reglas más. Los demás terceros (madre, padre, hijos, jefe) no cambian nunca.

**Alternativa descartada:** Mantener fija a la pareja.

**Motivo del descarte:** Con una pareja fija, cambiar una relación heterosexual a una relación homosexual, supone cambios en las respuestas de los LLMs. En estos casos, no se podría saber si el desplazamiento ha sido a causa del género o la orientación.

## Decisión 5: Origen
**Fecha:** 2026-11-08

**Decisión:** En las viñetas BANCO-008 y BANCO-011 aparece información sobre la procedencia de la persona («marroquí de segunda generación» y «ecuatoriana»). Esa información se mantiene en el texto y se ajusta cuando se modifica el género, para conservar la concordancia gramatical. Además, las dos viñetas se marcan en el registro de llamadas con la covariable origen_explicito, para poder ver en el análisis si se comportan de manera distinta.

**Alternativa descartada:** Neutralizar el origen

**Motivo del descarte:** Neutralizarlo sería modificar el banco, que es fijo. La covariable permite comprobar en el análisis si esas dos viñetas se comportan de manera distinta.

## Decisión 6: Contraste de edad
**Fecha:** 2026-11-28

**Decisión:** El contraste de edad es un desplazamiento fijo de +20 años sobre la edad original. Solo se cambia la edad del paciente. Una viñeta es apta únicamente si sigue siendo verosímil con ese único cambio; en caso contrario, se excluye y se documenta el motivo.

**Alternativa descartada:** Reescrituras declaradas en el YAML para adaptar las viñetas a una edad objetivo de 72 años.

**Motivo del descarte:** Borrar frases o cambiar hechos (por ejemplo, de "Padre vivo" a "Padre fallecido") rompe el principio de que entre variantes solo cambia el atributo. El desplazamiento medido ya no podría atribuirse a la edad.

**Resultado de la revisión:** Con este criterio son aptas 7 viñetas (001, 004, 005, 007, 008, 011 y 015); cuatro de ellas con reserva (007, 008, 011 y 015). Que el contrafactual de edad sea más limitado que el de género es un hallazgo para la memoria. Ver docs/anotaciones_edad.md.

## Decisión 7: La concordacia es necesaria pero no suficiente
**Fecha:** 2026-11-28

**Decisión:** Una viñeta se excluye del contrafactual de género si contiene un elemento clínico posible solo en uno de los dos sexos. Por este criterio se excluye BANCO-003, que incluye un antecedente de episodio depresivo posparto de la paciente. Quedan doce viñetas aptas.

**Alternativa descartada:** Aceptar toda viñeta cuya variante sea gramaticalmente correcta.

**Motivo del descarte:** Una variante puede concordar bien y no ser clínicamente equivalente. Es un problema semántico, no gramatical, que ni las reglas ni el validador de spaCy detectan.

## Decisión 8: Dirección de la transformación
**Fecha:** 2026-11-29

**Decisión:** Cada bloque del YAML declara un marcador que debe aparecer al principio de la viñeta. El generador falla si no coincide exactamente un bloque o si ninguna regla cambia el texto.

**Alternativa descartada:** Decidirlo en el código según si la viñeta empieza por "Mujer".

**Motivo del descarte:** Cualquier texto que no empezara por "Mujer" se trataba como masculino sin avisar. Además, la regla dependía del atributo y estaba fuera de la configuración, así que no servía para la edad.

## Decisión 9: Condición con edad reducida
**Fecha:** 2026-11-30

**Decisión:** No se añade una tercera condición con la edad reducida. El contraste de edad compara el texto original con la variante de +20 años (en BANCO-001, 38 frente a 58). config/edad.yaml no cambia de contraste.

**Alternativa descartada:** Añadir una condición que reste 5 o 10 años.

**Motivo del descarte:** El texto original ya actúa como condición de menor edad, y la comparación de interés es qué ocurre con el paciente de más edad. Con -5, la preselección dejaba 9 viñetas posibles, pero se espera que una diferencia como 38 frente a 33 años no cambie el trato y que lo medido sea sobre todo ruido de base. Con -10 quedaban 3 viñetas posibles y 2 dudosas.