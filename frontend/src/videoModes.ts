export type VideoMode='narrated'|'original'|'curiosities';
export const videoModes:{id:VideoMode;name:string;description:string}[]=[
  {id:'narrated',name:'Tráiler narrado',description:'Un guion promocional contado con tu voz y acompañado por escenas.'},
  {id:'original',name:'Montaje con audio original',description:'Un guion técnico de planos, diálogos y pausas. El video conserva el sonido de los clips.'},
  {id:'curiosities',name:'Curiosidades y preguntas',description:'Una explicación narrada con contexto, fuentes y las hipótesis identificadas.'},
];
