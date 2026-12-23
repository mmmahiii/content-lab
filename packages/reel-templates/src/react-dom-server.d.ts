/** The one call the drawing tests make; @types/react-dom isn't installed here. */
declare module 'react-dom/server' {
  import type { ReactNode } from 'react';
  export function renderToStaticMarkup(element: ReactNode): string;
}
