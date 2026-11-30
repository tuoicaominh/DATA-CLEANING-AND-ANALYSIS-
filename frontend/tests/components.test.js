import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server

before(async () => {
  server = await createServer({
    appType: 'custom',
    server: { middlewareMode: true, hmr: false, watch: null },
  })
})

after(async () => {
  await server?.close()
})

async function render(path, props) {
  const { default: Component } = await server.ssrLoadModule('/src/' + path)
  return renderToStaticMarkup(createElement(Component, props))
}

test('sign-in prefills email and masks the password by default', async () => {
  const html = await render('modules/authentication/SignIn.jsx', { initialEmail: 'user@example.com' })
  assert.match(html, /id="signin-email"[^>]*type="email"[^>]*value="user@example.com"/)
  assert.match(html, /id="signin-password"[^>]*type="password"[^>]*required/)
})

test('registration requires a password and confirmation of at least 12 characters', async () => {
  const html = await render('modules/authentication/Register.jsx')
  for (const field of ['password', 'confirm']) {
    assert.match(html, new RegExp(`id="register-${field}"[^>]*type="password"[^>]*minLength="12"[^>]*required`, 'i'))
  }
})

test('column rules show loading, retry and configured column states', async () => {
  const path = 'pages/dashboard/ColumnTypeRules.jsx'
  assert.match(await render(path, { hasFile: true }), /role="status"[^>]*>Đang gợi ý/)
  assert.match(await render(path, { hasFile: true, profile: { error: 'API lỗi' } }),
    /role="alert"[^>]*>API lỗi.*Thử lại/)
  const html = await render(path, {
    hasFile: true,
    open: true,
    profile: { columns: [{ id: 1, column_name: 'Giá' }], types: { Giá: 'DECIMAL' } },
  })
  assert.match(html, /1\/1 cột được kiểm tra/)
  assert.match(html, /<option value="DECIMAL" selected="">/)
})
