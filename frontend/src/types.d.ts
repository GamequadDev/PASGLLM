declare module 'cytoscape-cola' {
  import type { Ext } from 'cytoscape';
  const cola: Ext;
  export default cola;
}

declare module 'webcola' {
  const webcola: Record<string, unknown>;
  export default webcola;
}

declare module 'pdfmake/build/pdfmake' {
  const pdfMake: typeof import('pdfmake');
  export default pdfMake;
}

declare module 'pdfmake/build/fonts/Roboto' {
  import type { TFontContainer } from 'pdfmake/interfaces';
  const fontContainer: TFontContainer;
  export default fontContainer;
}

