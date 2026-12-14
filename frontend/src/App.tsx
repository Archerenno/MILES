import { Route, Routes } from "react-router";

import { sections as defaultSections, type Section } from "./sections/registry";
import NotFound from "./shell/NotFound";
import Shell from "./shell/Shell";

interface AppProps {
  sections?: readonly Section[];
}

export default function App({ sections = defaultSections }: AppProps) {
  return (
    <Routes>
      <Route element={<Shell sections={sections} />}>
        {sections.map(({ id, path, component: Component }) => (
          <Route key={id} path={path} element={<Component />} />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
