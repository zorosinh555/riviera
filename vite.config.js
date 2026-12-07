import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs'
import { createHash } from 'node:crypto'

const three = process.env.THREE_REPO || 'D:/repos/three.js'
const useLocalThree = existsSync(three + '/build/three.module.js')

export default defineConfig(({command}) => {
  const models = ['tower','apartment','tower-mobile','apartment-mobile'].map(name => {
    const source = name+(name.endsWith('-mobile') ? '.glb' : '-tour.glb')
    const digest = createHash('sha256').update(readFileSync('public/models/'+source)).digest('hex').slice(0,12)
    return {source, file: command==='build' ? name+'-'+digest+'.glb' : source}
  })
  return {
    define: {
      __TOWER_URL__:JSON.stringify('/models/'+models[0].file),
      __APARTMENT_URL__:JSON.stringify('/models/'+models[1].file),
      __MOBILE_TOWER_URL__:JSON.stringify('/models/'+models[2].file),
      __MOBILE_APARTMENT_URL__:JSON.stringify('/models/'+models[3].file)
    },
    ...(useLocalThree ? {
      resolve:{alias:[{find:/^three$/,replacement:three+'/build/three.module.js'},{find:/^three\/(addons|examples\/jsm)\//,replacement:three+'/examples/jsm/'}]},
      server:{fs:{allow:[process.cwd(),three]}}
    } : {}),
    plugins: [react(), {
      name:'ship-tour-assets',
      closeBundle() {
        mkdirSync('dist/models',{recursive:true})
        for (const {source,file} of models) cpSync('public/models/'+source,'dist/models/'+file)
        for (const name of ['rooms.json','navigation.json']) cpSync('public/models/'+name,'dist/models/'+name)
        mkdirSync('dist/media',{recursive:true})
        if (existsSync('public/media')) {
          for (const name of readdirSync('public/media')) {
            if (/^(chapter-\d|tower(-portrait)?|plan|\d\d_.+|marble-room-light|marble-wall-reflections)\.webp$/.test(name)
                || name==='exterior-sky.hdr' || name==='park-horizon.jpg' || name==='park-tree.png'
                || name==='references') {
              cpSync('public/media/'+name,'dist/media/'+name,{recursive:true})
            }
          }
        }
        if (existsSync('public/media/textures')) {
          mkdirSync('dist/media/textures',{recursive:true})
          for (const tex of readdirSync('public/media/textures')) {
            if (tex.endsWith('.webp')) cpSync('public/media/textures/'+tex,'dist/media/textures/'+tex)
          }
        }
      }
    }],
    build:{
      copyPublicDir:false,
      rollupOptions:{output:{manualChunks:{three:['three']}}}
    }
  }
})
