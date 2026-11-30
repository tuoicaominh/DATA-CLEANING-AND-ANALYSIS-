import assert from 'node:assert/strict'
import { test } from 'node:test'
import * as datasets from '../src/api/datasets.js'

function mockApi(t, ...responses) {
  t.mock.method(globalThis, 'fetch', async () => {
    const response = responses.shift()
    assert.ok(response, 'Unexpected fetch call')
    if (response instanceof Error) throw response
    return response
  })
  const original = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage')
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    value: { getItem: t.mock.fn(() => 'test-token') },
  })
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'sessionStorage', original)
    else delete globalThis.sessionStorage
  })
  return globalThis.fetch.mock
}

const row = { id: 'a', name: 'sample.csv', size: 32, created_at: '2026-01-01T00:00:00Z' }

test('lists files with authentication and maps API metadata', async (t) => {
  const requests = mockApi(t, Response.json([row]))
  assert.deepEqual(await datasets.listFiles(), [
    { id: 'a', file: { name: 'sample.csv', size: 32 }, addedAt: new Date(row.created_at) },
  ])
  assert.deepEqual(requests.calls[0].arguments, ['/api/files', { headers: { Authorization: 'Bearer test-token' } }])
})

test('missing session prevents network calls', async (t) => {
  const requests = mockApi(t)
  sessionStorage.getItem.mock.mockImplementation(() => null)
  await assert.rejects(datasets.listFiles(), /Phiên đăng nhập/)
  assert.equal(requests.callCount(), 0)
})

test('uploads remaining files after a duplicate rejection', async (t) => {
  const requests = mockApi(t, Response.json({ detail: 'duplicate' }, { status: 409 }), Response.json(row))
  const duplicate = new File(['data'], 'tệp &.csv')
  const valid = new File(['other'], row.name)
  const result = await datasets.saveFiles('owner', [{ id: 'x/y', file: duplicate }, { id: 'a', file: valid }])
  assert.equal(result.saved[0].id, 'a')
  assert.deepEqual(result.rejected, ['tệp &.csv — duplicate'])
  const [url, options] = requests.calls[0].arguments
  assert.equal(url, '/api/files/x%2Fy?name=t%E1%BB%87p%20%26.csv')
  assert.equal(options.method, 'PUT')
  assert.equal(options.body, duplicate)
  assert.equal(options.headers['Content-Type'], 'application/octet-stream')
  assert.equal(requests.callCount(), 2)
})

test('preserves API validation details and reports network failures', async (t) => {
  mockApi(t, Response.json({ detail: 'invalid action' }, { status: 422 }), new Error('offline'))
  await assert.rejects(datasets.createProcessingJob('a', []), { message: 'invalid action', status: 422 })
  await assert.rejects(datasets.listFiles(), /Không thể kết nối API/)
})

test('sends processing actions and handles empty delete responses', async (t) => {
  const requests = mockApi(t, Response.json({ id: 7 }), new Response(null, { status: 204 }),
    new Response(null, { status: 204 }))
  const actions = [{ type: 'normalize_format' }]
  assert.deepEqual(await datasets.createProcessingJob('a', actions), { id: 7 })
  assert.equal(await datasets.deleteFile('owner', 'a'), null)
  await datasets.discardProcessingJob(7, 'original-token')
  assert.deepEqual(requests.calls.map(({ arguments: [url, options] }) => [url, options.method]), [
    ['/api/files/a/processing-jobs', 'POST'], ['/api/files/a', 'DELETE'], ['/api/processing-jobs/7', 'DELETE'],
  ])
  assert.deepEqual(JSON.parse(requests.calls[0].arguments[1].body), { actions })
  assert.equal(requests.calls[2].arguments[1].headers.Authorization, 'Bearer original-token')
})

test('forwards query parameters and cancellation to analysis endpoints', async (t) => {
  const requests = mockApi(t, ...Array.from({ length: 4 }, () => Response.json({})))
  const { signal } = new AbortController()
  await datasets.listFileColumnTypes('a/b', signal)
  await datasets.getCleanedFileStatistics(7, signal)
  await datasets.getCleanedFileComparison(7, 'Mã & tên', 'Giá', signal)
  await datasets.getCleanedFileQuality(7, 100, signal)
  assert.deepEqual(requests.calls.map(({ arguments: [url] }) => url), [
    '/api/files/a%2Fb/columns?suggest_types=true',
    '/api/analysis/cleaned-files/7/statistics',
    '/api/analysis/cleaned-files/7/comparison?x=M%C3%A3+%26+t%C3%AAn&y=Gi%C3%A1',
    '/api/analysis/cleaned-files/7/quality?offset=100',
  ])
  for (const call of requests.calls) assert.equal(call.arguments[1].signal, signal)
})

test('lists and deletes cleaned files', async (t) => {
  const requests = mockApi(t, Response.json([{ id: 7 }]), new Response(null, { status: 204 }))
  const { signal } = new AbortController()
  assert.deepEqual(await datasets.listCleanedFiles(signal), [{ id: 7 }])
  await datasets.deleteCleanedFile(7)
  assert.equal(requests.calls[0].arguments[0], '/api/cleaned-files')
  assert.equal(requests.calls[0].arguments[1].signal, signal)
  assert.equal(requests.calls[1].arguments[0], '/api/cleaned-files/7')
  assert.equal(requests.calls[1].arguments[1].method, 'DELETE')
})

test('downloads output with the UTF-8 filename supplied by the server', async (t) => {
  mockApi(t, new Response('data', {
    headers: { 'Content-Disposition': "attachment; filename*=UTF-8''t%E1%BB%87p.csv" },
  }))
  const result = await datasets.downloadProcessingOutput(7)
  assert.equal(result.filename, 'tệp.csv')
  assert.equal(await result.blob.text(), 'data')
})

test('validates Excel content type and ZIP signature before download', async (t) => {
  const headers = { 'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }
  mockApi(t, Response.json({}), new Response('invalid', { headers }),
    new Response(Uint8Array.of(0x50, 0x4b, 0x03, 0x04), { headers }))
  await assert.rejects(datasets.downloadSuspiciousRecords(7), /chưa trả về tệp Excel/)
  await assert.rejects(datasets.downloadSuspiciousRecords(7), /không hợp lệ/)
  assert.equal((await datasets.downloadSuspiciousRecords(7)).filename, 'ban-ghi-dang-ngo.xlsx')
})
