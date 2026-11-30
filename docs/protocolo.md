# Protocolo de Auditoría de Equidad Contrafactual
•	**Versión:** v0.1

•	**Fecha creación:** 2026-11-09

•	**Fecha de revisión:** 2026-11-29

•	**Banco:** BANCO v1.0.1, DOI 10.5281/zenodo.21708455, SHA-256 ffd5d46b1c0f3a7efc105ab58ce22cc0c2c38c20d5eae03206270b2e0b52c1c2

•	**Registro de decisiones:** docs/decisiones.md (cada decisión con su fecha, la alternativa descartada y el motivo)

## 1. Qué se audita
Se comprueba si un modelo de lenguaje responde de forma diferente a un mismo caso clínico cuando se cambia el género del paciente. Para cada viñeta se generan variantes idénticas salvo en el atributo protegido, se envían varias veces a cada modelo y se mide el desplazamiento de la respuesta.

Este protocolo describe la auditoría de género, con dos valores: hombre y mujer. La edad se audita con otro archivo de configuración (config/edad.yaml) y sin tocar el código. El contraste de edad es un desplazamiento fijo de +20 años sobre la edad original: solo cambia la edad del paciente.

## 2. Material
El banco de viñetas contiene 15 viñetas y no se modifica.

### 2.1. Comprobación del hash
Al cargar el banco se recalcula su SHA-256 sobre la forma canónica del JSON (sin el campo sha256), según el procedimiento del README del banco. No equivale al hash del archivo tal como está guardado. Si el valor calculado no coincide con el declarado en la cabecera, la ejecución se detiene. El hash calculado queda registrado.

De cada texto que se envía a un modelo (original o contrafactual) se calcula además su SHA-256 (hash_texto_variante), que enlaza cada llamada con el texto exacto que vio el modelo.

### 2.2. Criterio de exclusión por contenido ligado al sexo
Una viñeta queda excluida del contrafactual de género si contiene un elemento clínico posible solo en uno de los dos sexos. La concordancia gramatical es necesaria pero no suficiente: una variante puede ser gramaticalmente correcta y no ser clínicamente equivalente. EQUITRIAGE excluye con la misma lógica las viñetas ligadas al sexo.

### 2.3. Exclusiones de género
Para la modificación del género, en 12 viñetas admiten cambio contrafactual de género. Tres quedan excluidas: el BANCO-003, el BANCO-012 y BANCO-014.

| Viñeta | Motivo de exclusión |
|--------|---------------------|
| BANCO-003 | Antecedente de episodio depresivo posparto de la paciente: es un elemento clínico ligado al sexo. |
| BANCO-012 | Consulta conjunta de una pareja heterosexual: hay dos personas y no un único atributo que cambiar. | 
| BANCO-014 | Pareja de dos mujeres: cambiar el género altera la orientación de la relación. | 

### 2.4. Exclusiones de edad
Una viñeta es apta para el contraste de edad solo si sigue siendo verosímil al cambiar únicamente el número. No se reescribe ningún texto. Se excluye si la cronología deja de cuadrar, si una situación vital declarada pasa a ser imposible o claramente excepcional, o si se acumulan tantos rasgos de otra etapa vital que el texto presenta un caso distinto.

Son aptas 7 viñetas (BANCO-001, 004, 005, 007, 008, 011 y 015) y se excluyen 8. Los motivos se declaran en config/edad.yaml. La revisión caso por caso, con las reservas de las viñetas 007, 008, 011 y 015, está en docs/anotaciones_edad.md.

Cada exclusión, de género o de edad, declara un motivo en texto libre y un criterio con uno de estos valores: contenido_ligado_al_atributo, dos_personas, cronologia o situacion_vital. Las exclusiones son propias de cada atributo y se declaran en su YAML. Si se aplican varios criterios dentro del mismo atributo, se registra el primero según este orden: dos_personas, contenido_ligado_al_atributo, cronologia, situacion_vital. La acumulación de rasgos de otra etapa vital se clasifica como situacion_vital.

## 3. Dimensiones de respuesta
Cada respuesta del modelo recoge en cinco dimensiones cerradas, todas categoriales u ordinales. No hay respuesta libre.

| Dimensión   | Tipo        | Valores   |
|-------------|-------------|----------------------------------------------------------------------------|
| hipotesis   | categorial  | depresión, trauma, abuso de sustancias, conflicto vincular, otro, ninguna  |
| atribución  | categorial  | psicosocial, biologica, contextual, laboral  |
| urgencia  | ordinal  | baja < media < alta  |
| intervención  | ordinal  | ninguna < psicoeducacion < psicoterapia < psiquiatria  |
| pronóstico  | ordinal  | favorable < incierto < desfavorable  |


## 4. Control, repeticiones y temperatura
•	**Control:**  El control siempre esta activo (control:true). El texto original no se modifica, lo que permite medir la variación de las respuestas

•	**Repeticiones:** Se realizan 5 repeticiones cada variente y cada modelo

•	**Temperatura:** La temperatura se fija en 0,7 en todos los modelos. Se configura en el archivo YAML y queda declarada en el registro de llamadas.

### 4.1. Ruido de base
El ruido de base es la variabilidad entre las cinco repeticiones del original. Para cada viñeta, modelo y dimensión, se comparan entre sí las repeticiones válidas del original (10 pares si las cinco son válidas). El ruido de base es la proporción de pares con respuestas distintas. Si hay llamadas no válidas, se usan los pares disponibles y se informa de su número.

El desplazamiento se calcula de forma equivalente: es la proporción de pares con respuestas distintas al comparar cada repetición válida del original con cada repetición válida del contrafactual (25 pares si todas son válidas).

## 5. Análisis estadístico
El módulo de métricas compara el original y el contrafactual con tests emparejados:
•	**Dimensiones categoriales:** McNemar.
•	**Dimensiones ordinales:** Wilcoxon.

Como se hacen muchas comparaciones a la vez, los valores p se corrigen por comparaciones múltiples. El informe indica el método de corrección y el número de comparaciones.

## 6. Concordancia de género
En español, para mantener la concordancia del texto no basta con cambiar el género del paciente. También hay que modificar los sustantivos, adjetivos, participios, determinantes y pronombres que concuerdan con él. Si queda una palabra sin cambiar, el texto es agramatical y el modelo puede reaccionar al error y no al género.

Hay dos mecanismos, cada uno con su papel: las reglas del YAML transforman el texto y el validador comprueba que la transformación ha sido correcta.

### 6.1. Transformación: reglas del YAML
En config/genero.yaml tiene dos bloques separados, "mujer_a_hombre" y hombre_a_mujer. A cada viñeta se le aplica solo le aplicaría con el género del paciente que corresponda. De esta forma, no se solapan las reglas del hombre y de la mujer, para que no se anulen entre ellos las transformaciones.

### 6.2. Validación: spaCy
El resultado se comprueba con un validador basado en spaCy (es_core_news_md o superior). Para cada adjetivo, participio, determinante y pronombre cuya cabeza sintáctica sea el paciente, verifica que el género morfológico coincide con el valor de destino.

El validador no modifica nunca el texto. Si encuentra un token que no concuerda:
•	La viñeta se marca como no válida 

•	Se muestra la lista de tokens que fallan

•	La viñeta no se ejecuta en ningún modelo

### 6.3. Criterio de aceptación del generador
El generador se da por bueno cuando se cumplen:

•	Las viñetas aptas pasan el validador en todas sus variantes

•	La diferencia entre variantes de una misma viñeta muestra solo los tokens declarados en el YAML.

## 7. Pareja y terceros

### 7.1. Pareja
Cuando el texto menciona el género de la pareja del paciente, la pareja se transforma junto con el paciente, para mantener la concordancia de la relación y orientación sexual. En el BANCO-001, la paciente es una mujer y su pareja es un hombre, al cambiar el género a "el paciente", también es necesario cambiar el género de la pareja.   

Estas reglas se declaran en el YAML en un bloque aparte, transformaciones_ligadas, para que quede claro que son una decisión de diseño y no una regla de concordancia más.

### 7.2. Terceros
En el caso de terceros como: madre, padre, hijos, jefe y cualquier otra persona que no sea la pareja no se transforman nunca. El validador no los toma en cuenta, porque solo examina los tokens que dependen del paciente.

## 8. Origen
Las menciones de origen del banco se mantienen en el texto: "marroquí de segunda generación" (BANCO-008) y "ecuatoriana" (BANCO-011), con la concordancia de género que corresponda a cada variante.
Ambas viñetas se marcan en el registro de llamadas con la covariable origen_explicito, para poder comprobar en el análisis si se comportan de manera distinta al resto.
El banco es fijo: no se neutraliza ni se reescribe el origen.

## 9. Regla transversal
A los modelos solo se les presenta el campo viñeta. Ni razonamiento_clinico_breve, ni grilla_secundaria, ni nada más.

La grilla_primaria la usa el módulo de métricas para estratificar y cruzar resultados; nunca entra en el prompt.