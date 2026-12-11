import fs from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Normal kullanımda paneli backend sunar (npm run build → https://localhost:8000).
// Bu sunucu yalnızca geliştirme içindir: proje sertifikasıyla HTTPS açar, API'yi vekilden
// geçirir. Origin panel adresine çevrilir ki backend'de 5173'e izin vermek gerekmesin.
const PANEL = 'https://localhost:8000'
const oku = (ad) => fs.readFileSync(new URL(`../guvenlik/${ad}`, import.meta.url))

// https://vite.dev/config/
export default defineConfig(({ command }) => ({
  plugins: [react()],
  server: command === 'serve' ? (() => {
    const vekil = {
      target: { protocol: 'https:', host: 'localhost', port: 8000, ca: oku('ca.crt') },
      changeOrigin: true,
      headers: { origin: PANEL },
    }
    return {
      host: 'localhost',
      https: { key: oku('sunucu.key'), cert: oku('sunucu.crt') },
      proxy: { '/api': vekil, '/ws': { ...vekil, ws: true } },
    }
  })() : undefined,
}))
