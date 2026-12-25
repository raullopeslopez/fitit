// Lo que ofrece un aviso: volver atrás, o volver a mandarlo.
export const botonDe = (aviso) =>
  aviso.foto || aviso.deshacer ? 'Deshacer' : aviso.reintentar ? 'Reintentar' : null

// Lo último que ha pasado, con cómo se deshace. Uno a la vez: el siguiente lo
// sustituye.
export default function Aviso({ texto, boton, onBoton }) {
  return (
    <div className="ent-aviso" role="status">
      <span>{texto}</span>
      {boton && (
        <button type="button" onClick={onBoton}>
          {boton}
        </button>
      )}
    </div>
  )
}
