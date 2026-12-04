import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { cpSync, existsSync } from 'node:fs'
const three = process.env.THREE_REPO || 'D:/repos/three.js'
const useLocalThree = existsSync(three + '/build/three.module.js')
export default defineConfig({
  plugins:[react(), {name:'ship-optimized-assets', closeBundle(){
    for(const name of ['media','models']) if(existsSync('public/'+name)) cpSync('public/'+name,'dist/'+name,{recursive:true})
  }}],
  ...(useLocalThree ? {
    resolve:{alias:[{find:/^three$/,replacement:three+'/build/three.module.js'},{find:/^three\/(addons|examples\/jsm)\//,replacement:three+'/examples/jsm/'}]},
    server:{fs:{allow:[process.cwd(),three]}}
  } : {}),
  build:{copyPublicDir:false},
})
