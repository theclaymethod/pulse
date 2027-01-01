// Serve the frozen Relay scene without page chrome for capture.mjs.
import {createServer} from 'node:http'
import {readFile, realpath} from 'node:fs/promises'
import {extname, join} from 'node:path'

if (!process.argv[2]) throw Error('usage: node launch/relic/relay.mjs SCENE_DIRECTORY [PORT]')
const root = await realpath(process.argv[2])
const bare = '<style>header,footer,#message,#title-overlay{display:none!important}body{display:block}main{height:100%}</style>'
const types = {'.js':'text/javascript', '.wasm':'application/wasm', '.webp':'image/webp', '.json':'application/json', '.html':'text/html'}
const server = createServer(async (req, res) => {
  const name = req.url.split('?')[0].slice(1) || 'index.html'
  if (!/^[a-zA-Z0-9_-]+[.][a-zA-Z0-9_.-]+$/.test(name)) return res.writeHead(404).end()
  try {
    const path = join(root, name)
    if (await realpath(path) !== path) return res.writeHead(404).end()
    const data = await readFile(path)
    res.writeHead(200, {'Content-Type': types[extname(name)] || 'application/octet-stream'})
    res.end(name === 'index.html' ? data.toString() + bare : data)
  } catch (error) {
    if (error.code !== 'ENOENT') console.error(error)
    res.writeHead(error.code === 'ENOENT' ? 404 : 500).end()
  }
})
server.listen(Number(process.argv[3] ?? 17931), '127.0.0.1', () => console.log('http://127.0.0.1:' + server.address().port + '/'))
