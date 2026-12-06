// Plantilla común de los documentos de Assets/Models (diccionario, reglas de acceso)

#let rojo = rgb("#d0021b")
#let gris = rgb("#6b6b6b")
#let fondo = rgb("#f6f1ec")
#let linea = rgb("#d9d4cf")

#let documento(cabecera: "", titulo: "", cuerpo) = {
  set page(paper: "a4", margin: (x: 2cm, top: 1.6cm, bottom: 1.8cm),
    footer: context align(right, text(8pt, fill: gris, counter(page).display("1 / 1", both: true))))
  set text(font: "DejaVu Sans", size: 9.5pt, lang: "es")
  set par(justify: false, leading: 0.6em)
  show raw: set text(font: "DejaVu Sans Mono", size: 8pt)
  show heading.where(level: 2): it => block(above: 1.2em, below: 0.6em, text(12pt, weight: "bold", it.body))
  show heading.where(level: 3): it => block(above: 0.9em, below: 0.5em, text(10pt, weight: "bold", it.body))

  text(9pt, fill: rojo, weight: "bold", font: "DejaVu Sans Mono", tracking: 0.5pt, upper(cabecera))
  v(-0.4em)
  line(length: 100%, stroke: 0.5pt + linea)
  v(0.2em)
  text(19pt, weight: "bold", titulo)
  v(-0.5em)
  rect(width: 1.6cm, height: 3pt, fill: rojo, stroke: none)
  v(0.2em)
  cuerpo
}

// Línea "BD: ...   Usuario: ..."
#let origen(bd, usuario) = block(below: 0.5em, {
  text(8pt, fill: rojo, "BD: ")
  raw(bd)
  // false: el dato no es del usuario y no se muestra la parte "Usuario:"
  if usuario != false {
    h(1.2em)
    text(8pt, fill: gris, "Usuario: ")
    if usuario == none { text(8pt, fill: gris, raw("— (no forma parte de Usuario)")) } else { raw(usuario) }
  }
})

// Tabla con cabecera en rojo; filas: arrays de celdas
#let tabla(columnas: (1fr, 1fr, 1.6fr), cabeceras: ("Valor interno", "Etiqueta", "Descripción"),
           mono-primera: true, ..filas) = table(
  columns: columnas,
  stroke: (x, y) => (bottom: 0.5pt + linea),
  fill: (x, y) => if y == 0 { fondo },
  inset: (x: 5pt, y: 4pt),
  ..cabeceras.map(c => text(8pt, fill: rojo, font: "DejaVu Sans Mono", upper(c))),
  ..filas.pos().flatten().enumerate().map(((i, c)) =>
    if mono-primera and calc.rem(i, columnas.len()) == 0 and type(c) == str { raw(c) } else { c })
)

#let nota(cuerpo) = block(above: 0.5em, below: 0.4em, text(fill: gris, style: "italic", cuerpo))
