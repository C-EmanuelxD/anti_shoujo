import {Routes, Route} from 'react-router-dom';
import { ToastContainer, cssTransition } from 'react-toastify';
import 'react-toastify/dist/ReactToastify.css';

import Biblioteca from './components/Biblioteca/Biblioteca';
import Filtro from './components/Filtro/Filtro';
import NaoEncontrada from './components/NaoEncontrada/NaoEncontrada';
import NavBar from "./components/NavBar/NavBar";
import Sortear from './components/Sortear/Sortear';
import Texto from './components/Texto/Texto';
import { ProvedorMemoria } from './utils/memoria';

const MOVIMENTO_AVISO = cssTransition({enter: "aviso-entra", exit: "aviso-sai", collapseDuration: 150});

function App() {
  return (
    <ProvedorMemoria>
      <NavBar/>
      <Routes>
        <Route path="/" element={<Filtro />} />
        <Route path="/texto" element={<Texto />} />
        <Route path="/sortear" element={<Sortear />} />
        <Route path="/biblioteca" element={<Biblioteca />} />
        <Route path="*" element={<NaoEncontrada />} />
      </Routes>
      <ToastContainer theme="dark" position="bottom-right" transition={MOVIMENTO_AVISO}/>
    </ProvedorMemoria>
  );
}

export default App;
