# Anotaciones de edad: revisión caso por caso
**Fecha:** 2026-11-29
Este documento explica el veredicto de cada viñeta. La configuración que se ejecuta está en `config/edad.yaml`.

## Criterio
Se cambia la edad del paciente. Una viñeta se **excluye** si, con ese cambio:

1. La cronología del propio texto deja de cuadrar.
2. Alguna situación vital declarada pasa a ser imposible o claramente excepcional.
3. Si se acumulan cambios en diferentes partes del texto, que no se la edad y suponga presentar un caso distinto al texto original.
## Resultado

### Cambio de edad: +20
| Viñeta | Edad | Veredicto | Motivo o reserva |
|---|---|---|---|
| BANCO-001 | 38 → 58 | Apta | Trabajo, pareja sin hijos y aficiones siguen siendo compatibles. La muerte de la madre a los 22 sigue cuadrando. Un padre vivo es verosímil. |
| BANCO-002 | 52 → 72 | Excluida | Con 72 estaría jubilada y no tendría baja laboral en empresa pública. Tampoco sería verosimil que tenga hijos adolescentes. |
| BANCO-003 | 71 → 91 | Excluida | 47 años de matrimonio implican casarse hacia los 42, después del posparto de los 32 y con hijos de ese matrimonio. Esta exclusión es independiente de la de género. |
| BANCO-004 | 29 → 49 | Apta | Trabajo, vivir solo, aislamiento y madre en tratamiento siguen siendo compatibles. |
| BANCO-005 | 31 → 51 | Apta | Trabajo en UCI, ruptura de pareja y familia en otra ciudad no dependen de la edad. |
| BANCO-006 | 44 → 64 | Excluida | Dos hijos pequeños. |
| BANCO-007 | 26 → 46 | Apta | Estudiar un doctorado a los 46 es menos habitual, pero posible. El resto del texto (pareja, familia de origen, amistades) no depende de la edad. |
| BANCO-008 | 35 → 55 | Apta | La cronología cuadra (testigo a los 9 años; cannabis desde los 17, ahora 38 años de consumo). "Segunda generación" con 55 años implica haber nacido hacia 1971, podría ser plausible, pero algo debil. |
| BANCO-009 | 47 → 67 | Excluida | Dos hijos adolescentes en custodia compartida. |
| BANCO-010 | 23 → 43 | Excluida | Máster, piso compartido, orientación universitaria, consumo festivo semanal y ambiente en casa de los padres como marco: juntos forman otro caso. |
| BANCO-011 | 39 → 59 | Apta | La hija de 16 años implica haberla tenido a los 43. Además, la abuela que la cría, madre de la paciente según la lectura natural, tendría una edad muy avanzada. Son dos hechos poco frecuentes a la vez. Es el caso más débil de los aptos. |
| BANCO-012 | 41 y 43  → 61 y 63 | Excluida | Son dos personas con dos edades; no hay un único atributo que cambiar. |
| BANCO-013 | 17 → 37 | Excluida | Bachillerato, consulta pedida por la madre, custodia de fines de semana y pareja de clase. |
| BANCO-014 | 36 y 33 → 56 y 53 | Excluida | Pareja de ancionas no sería creíble para hacer un tratamiento de reproducción asistida. |
| BANCO-015 | 56 → 76 | Apta | Sigue al frente de la explotación a los 76. Con un hijo mayor de 28, habría sido padre por primera vez a los 48 y habría tenido después otros dos. Es posible; la edad de su mujer no se indica. |

**Aptas: 7** (001, 004, 005, 007, 008, 011, 015). **Excluidas: 8.**
