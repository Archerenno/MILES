import { Fragment } from "react";
import { Route, Routes } from "react-router";

import { actions as defaultActions, type Action } from "./actions/registry";
import { sections as defaultSections, type Section } from "./sections/registry";
import NotFound from "./shell/NotFound";
import Shell from "./shell/Shell";

interface AppProps {
  sections?: readonly Section[];
  actions?: readonly Action[];
}

export default function App({
  sections = defaultSections,
  actions = defaultActions,
}: AppProps) {
  return (
    <Routes>
      <Route element={<Shell sections={sections} actions={actions} />}>
        {sections.map(({ id, path, component: Component, routes = [] }) => (
          <Fragment key={id}>
            <Route path={path} element={<Component />} />
            {routes.map(({ path: subPath, component: SubPage }) => (
              <Route key={subPath} path={`${path}/${subPath}`} element={<SubPage />} />
            ))}
          </Fragment>
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
