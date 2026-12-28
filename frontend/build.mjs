import { build } from 'vite'
import vue from '@vitejs/plugin-vue'
import { readFile, writeFile } from 'node:fs/promises'

const globals = {
  vue: '__AUTO_MAS_HOST__.vue',
  'ant-design-vue': '__AUTO_MAS_HOST__.antd',
  '@ant-design/icons-vue': '__AUTO_MAS_HOST__.icons',
  '@auto-mas/host': '__AUTO_MAS_HOST__.host',
  '@auto-mas/ui': '__AUTO_MAS_HOST__.ui',
  '@auto-mas/blocks': '__AUTO_MAS_HOST__.blocks',
}
const outDir = '../src/baah_adapter/ui'
for (const page of ['account', 'configs']) {
  await build({
    plugins: [vue()],
    build: {
      outDir,
      emptyOutDir: false,
      lib: {
        entry: 'src/entries/' + page + '.ts',
        formats: ['iife'],
        name: '__AUTO_MAS_PLUGIN_MODULE__',
        fileName: () => page + '.js',
        cssFileName: page,
      },
      rollupOptions: { external: Object.keys(globals), output: { globals, exports: 'default' } },
    },
  })
  const file = outDir + '/' + page + '.css'
  const css = await readFile(file, 'utf8')
  await writeFile(
    file,
    '@scope (.mas-plugin-root[data-plugin-id="baah_adapter"]) {\n' + css + '\n}\n',
  )
}
