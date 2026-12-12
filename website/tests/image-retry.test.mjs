import test from 'node:test'
import assert from 'node:assert/strict'
import { responsiveSource, retrySource } from '../src/ui/responsive.js'

test('повторна спроба фото — одна копія 640 px з іншою адресою', () => {
  assert.equal(retrySource('/media/abc-123.webp'), '/api/public/media/abc-123.webp?w=640&retry=1')
  assert.equal(retrySource('/api/public/catalog/7/photo'), '/api/public/catalog/7/photo?w=640&retry=1')
  assert.notEqual(retrySource('/media/abc-123.webp'), responsiveSource('/media/abc-123.webp').src)
})

test('чужі адреси й blob отримують лише позначку повтору', () => {
  assert.equal(retrySource('https://cdn.example/x.jpg?v=2'), 'https://cdn.example/x.jpg?v=2&retry=1')
  assert.equal(retrySource('blob:abc'), 'blob:abc')
  assert.equal(retrySource(''), '')
})
