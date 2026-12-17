const path = require('path');
const root = __dirname;
module.exports = {
  apps: [
    {
      name: 'contabilidade-residencial-api',
      cwd: path.join(root, 'backend'),
      script: path.join(root, 'backend/.venv/bin/python'),
      interpreter: 'none',
      args: '-m uvicorn app.main:app --host 127.0.0.1 --port 8000',
      autorestart: true
    },
    {
      name: 'contabilidade-residencial-web',
      cwd: path.join(root, 'frontend'),
      script: path.join(root, 'frontend/node_modules/vite/bin/vite.js'),
      interpreter: 'node',
      args: ['preview', '--host', process.env.WEB_HOST || '127.0.0.1', '--port', '5175', '--strictPort'],
      autorestart: true
    }
  ]
};
