import { EsFavorito } from './Favorito.jsx'

// El nombre de una fila y, si es favorito, su estrella (#561). Va con la última
// palabra: si no caben las dos, bajan juntas. Sin serlo, el nombre a secas.
export default function ConEstrella({ texto, si }) {
  if (!si) return texto
  const corte = texto.lastIndexOf(' ') + 1
  return (
    <>
      {texto.slice(0, corte)}
      <span className="con-estrella">
        {texto.slice(corte)}
        <EsFavorito si />
      </span>
    </>
  )
}
