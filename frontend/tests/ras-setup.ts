import { config } from '@vue/test-utils'
import { beforeEach } from 'vitest'

beforeEach(() => {
  config.global.stubs = {
    transition: false,
    'router-link': true,
  }
})
