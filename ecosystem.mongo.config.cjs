const os = require('os');
const path = require('path');
const state = path.join(os.homedir(), '.local/state/contabilidade-residencial');
module.exports = {
  apps: [{
    name: 'contabilidade-residencial-mongo',
    script: '/usr/bin/mongod',
    interpreter: 'none',
    args: ['--dbpath', path.join(state, 'mongodb'), '--bind_ip', '127.0.0.1',
      '--port', '27018', '--auth', '--logpath', path.join(state, 'mongod.log')],
    autorestart: true
  }]
};
