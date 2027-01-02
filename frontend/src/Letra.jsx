// Una letra de «Fitit», en su propio grupo: las animaciones las mueven y las
// aplastan por separado. Los puntos de las íes van aparte (`marca.js`).
export default function Letra({ letra, ...props }) {
  return (
    <g {...props}>
      <path d={letra.d} />
    </g>
  )
}
