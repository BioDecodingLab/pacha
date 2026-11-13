/** The entry of the window's page: it mounts the application into the page's root element. */

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import { App } from './App.tsx';
import './styles/base.css';
import './styles/shell.css';

const root = document.getElementById('root');
if (root === null) {
  throw new Error('index.html lacks the element #root that the window mounts into.');
}
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
