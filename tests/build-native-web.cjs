// Compile just the feature screen for verify_native_web.py. Read deps in place.
const fs = require('node:fs');
const path = require('node:path');
const deps = path.resolve(process.env.MAIL_NODE_MODULES || 'node_modules');
const esbuild = require(path.join(deps, 'esbuild'));
const client = path.resolve(__dirname, '..', 'client');
if (!process.argv[2]) throw Error('Pass an unused test output folder.');
const dest = path.resolve(process.argv[2]);
fs.mkdirSync(dest);
esbuild.buildSync({
  stdin: {
    contents: "import {createRoot} from 'react-dom/client';" +
        "import {PlanetMailView} from './PlanetMailView';" +
        "createRoot(document.getElementById('root')!).render(<PlanetMailView onBack={()=>{}} />);",
    resolveDir: client, loader: 'tsx',
  },
  outfile: path.join(dest, 'integration.js'),
  nodePaths: [deps], bundle: true, jsx: 'automatic', platform: 'browser',
  alias: {'react-native': 'react-native-web'},
  define: {'process.env.NODE_ENV': '"production"'},
});
fs.writeFileSync(path.join(dest, 'index.html'),
  '<!doctype html><html lang="en"><head><title>Planet Mail · Native view</title>' +
  '<meta name="viewport" content="width=device-width,initial-scale=1">' +
  '<style>*{box-sizing:border-box}body,html{margin:0;height:100%}' +
  '#root{height:100%;display:flex;flex-direction:column}</style></head>' +
  '<body><div id="root"></div><script src="/integration.js"></script></body></html>');
console.log('Built browser test for PlanetMailView.');
