import { beforeEach, describe, expect, it, vi } from 'vitest'

const state = vi.hoisted(() => ({
  requestInterceptor: undefined as any,
  responseInterceptor: undefined as any,
  axiosRequest: vi.fn(),
  store: { accessToken: 'access-1', tokenType: 'Bearer', refreshingToken: vi.fn().mockResolvedValue(undefined) },
  routerPush: vi.fn(),
}))

vi.mock('axios', () => ({
  default: {
    create: vi.fn(() => ({
      interceptors: {
        request: { use: (fn: any) => { state.requestInterceptor = fn } },
        response: { use: (ok: any, bad: any) => { state.responseInterceptor = bad } },
      },
      get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn(),
    })),
    request: state.axiosRequest,
  },
}))

vi.mock('../../src/stores/user', () => ({ useUserStore: () => state.store }))
vi.mock('../../src/router', () => ({ default: { push: state.routerPush } }))

describe('Б41 — Client / Axios interceptor', () => {
  beforeEach(async () => {
    state.requestInterceptor = undefined
    state.responseInterceptor = undefined
    state.axiosRequest.mockReset()
    state.store.refreshingToken.mockClear()
    state.store.accessToken = 'access-1'
    state.routerPush.mockClear()
    vi.resetModules()
    await import('../../src/stores/api/base')
  })

  it('sets Authorization, refreshes protected 401 and redirects on refresh failure', async () => {
    const config: any = { headers: {} }
    expect(state.requestInterceptor(config).headers.Authorization).toBe('Bearer access-1')

    state.store.accessToken = 'new-access'
    state.axiosRequest.mockResolvedValue({ data: { ok: true } })
    const error: any = { response: { status: 401 }, config: { url: 'projects', headers: {} } }
    const result = await state.responseInterceptor(error)
    expect(state.store.refreshingToken).toHaveBeenCalledTimes(1)
    expect(error.config.headers.Authorization).toBe('Bearer new-access')
    expect(state.axiosRequest).toHaveBeenCalledWith(error.config)
    expect(result).toEqual({ data: { ok: true } })

    const loginError: any = { response: { status: 401 }, config: { url: 'users/login', headers: {} } }
    await expect(state.responseInterceptor(loginError)).rejects.toBe(loginError)
    const refreshError: any = { response: { status: 401 }, config: { url: 'users/refresh', headers: {} } }
    await expect(state.responseInterceptor(refreshError)).rejects.toBe(refreshError)
    expect(state.routerPush).toHaveBeenCalledWith({ name: 'login' })
  })
})
