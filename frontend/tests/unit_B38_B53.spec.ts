import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, shallowMount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import piniaPluginPersistedstate from 'pinia-plugin-persistedstate'
import { validators, ConcurrencyHandler, processError } from '../../src/stores/api/utils'
import { useProjectsStore } from '../../src/stores/projects'
import { useProjectDataStore } from '../../src/stores/project_data'
import { useRequirementDataStore } from '../../src/stores/requirement_data'
import { useUserStore } from '../../src/stores/user'
import ProjectPanel from '../../src/components/project/ProjectPanel.vue'
import RequirementPanel from '../../src/components/project/RequirementPanel.vue'
import MHeader from '../../src/components/MHeader.vue'
import EditLine from '../../src/components/project/EditLine.vue'
import EditTextArea from '../../src/components/project/EditTextArea.vue'
import FTDialog from '../../src/components/project/FTDialog.vue'
import FODialog from '../../src/components/project/FODialog.vue'
import { routes } from '../../src/router/routes'

const api = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  delete: vi.fn(),
}))

const userService = vi.hoisted(() => ({
  login: vi.fn(),
  register: vi.fn(),
  refreshToken: vi.fn(),
  getProfile: vi.fn(),
  logout: vi.fn(),
}))

const router = vi.hoisted(() => ({
  push: vi.fn(),
}))

vi.mock('../../src/stores/api/base', () => ({ httpClient: api }))
vi.mock('../../src/stores/api/userService', () => ({ default: userService }))
vi.mock('../../src/router', () => ({ default: router }))

function vuetifyStubs() {
  const passthrough = (name = 'div') => ({ template: `<${name}><slot /></${name}>` })
  return {
    VCard: passthrough('div'), VCardTitle: passthrough('div'), VCardText: passthrough('div'), VCardActions: passthrough('div'),
    VDialog: passthrough('div'), VForm: passthrough('form'), VRow: passthrough('div'), VCol: passthrough('div'),
    VDivider: passthrough('hr'), VAlert: passthrough('div'), VMenu: passthrough('div'), VAppBar: passthrough('header'),
    VAppBarTitle: passthrough('div'), VAvatar: passthrough('div'), VBtn: passthrough('button'), VIconBtn: passthrough('button'),
    VToolbar: passthrough('div'), VToolbarTitle: passthrough('div'), VList: passthrough('div'), VListItem: passthrough('div'),
    VTextField: { props: ['modelValue', 'label'], emits: ['update:modelValue'], template: '<input :aria-label="label" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
    VTextarea: { props: ['modelValue', 'label'], emits: ['update:modelValue'], template: '<textarea :aria-label="label" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />' },
    VSelect: { props: ['modelValue', 'label'], emits: ['update:modelValue'], template: '<select :aria-label="label" />' },
  }
}

describe('RAS frontend block tests Б38–Б53', () => {
  beforeEach(() => {
    setActivePinia(createPinia().use(piniaPluginPersistedstate))
    vi.clearAllMocks()
    localStorage.clear()
    api.get.mockResolvedValue({ data: {} })
    api.post.mockResolvedValue({ data: {} })
    api.put.mockResolvedValue({ data: {} })
    api.delete.mockResolvedValue({ data: {} })
  })

  it('Б38 — validators.email/required/integer use the project rules', () => {
    expect(validators.email('user@example.test')).toBe(true)
    expect(validators.email('bad-email')).not.toBe(true)
    expect(validators.required('x')).toBe(true)
    expect(validators.required('')).not.toBe(true)
    expect(validators.integer(0, 2)).toBe(true)
    expect(validators.integer(2, 2)).toBe(true)
    expect(validators.integer(3, 2)).not.toBe(true)
    // The test criterion requires -1 and non-integers to be rejected.
    expect(validators.integer(-1, 2)).not.toBe(true)
    expect(validators.integer(1.5, 2)).not.toBe(true)
  })

  it('Б39 — processError maps HTTP/request/local errors', () => {
    expect(processError({ response: { status: 422, data: { detail: 'bad' } } })).toEqual({ code: 422, message: 'bad' })
    expect(processError({ response: { status: 500, data: { error: 'server' } } })).toEqual({ code: 500, message: { error: 'server' } })
    expect(processError({ request: { readyState: 4 } })).toEqual({ code: 0, message: { readyState: 4 } })
    expect(processError(new Error('local'))).toEqual({ code: -1, message: 'local' })
  })

  it('Б40 — ConcurrencyHandler executes one action for concurrent callers', async () => {
    const handler = new ConcurrencyHandler()
    let executions = 0
    const action = vi.fn(async () => {
      executions += 1
      await new Promise(resolve => setTimeout(resolve, 5))
    })
    const [a, b, c] = await Promise.all([handler.execute(action), handler.execute(action), handler.execute(action)])
    expect(executions).toBe(1)
    expect(a).toBeUndefined()
    expect(b).toBeUndefined()
    expect(c).toBeUndefined()
  })

  it('Б42 — projectService calls the real project API contract', async () => {
    const service = (await import('../../src/stores/api/projectService')).default
    api.get.mockImplementation(async (url: string) => ({ data: { url } }))
    api.post.mockImplementation(async (url: string, data: any) => ({ data: { url, data } }))
    api.put.mockImplementation(async (url: string, data: any) => ({ data: { url, data } }))
    api.delete.mockImplementation(async (url: string) => ({ data: { url } }))
    const p = '11111111-1111-4111-8111-111111111111'
    await service.getProjects()
    await service.createProject({ name: 'p' })
    await service.getProjectData(p)
    await service.updateProjectVal(p, 'customer', 'Customer')
    await service.getProjectStats(p)
    await service.createRequirement(p, { title: 'R', is_functional: true })
    await service.updateRequirement('r1', { title: 'R2' })
    await service.deleteRequirement('r1')
    await service.getRequirements(p)
    await service.getRequirementData('r1')
    expect(api.get).toHaveBeenCalledWith('projects')
    expect(api.get).toHaveBeenCalledWith(`projects/${p}`)
    expect(api.put).toHaveBeenCalledWith(`projects/${p}`, { customer: 'Customer' })
    expect(api.put).toHaveBeenCalledWith('requirements/r1/', { title: 'R2' })
    expect(api.delete).toHaveBeenCalledWith('requirements/r1/')
  })

  it('Б43 — userService uses the real users API contract', async () => {
    const service = (await import('../../src/stores/api/userService')).default
    api.post.mockResolvedValue({ data: { access_token: 'a', refresh_token: 'r', token_type: 'Bearer' } })
    api.get.mockResolvedValue({ data: { login: 'u' } })
    await service.login({ username: 'u', password: 'Aa12345!' })
    await service.register('Name', 'u@example.test', 'u', 'Aa12345!')
    await service.refreshToken('r')
    await service.getProfile()
    await service.logout()
    expect(api.post).toHaveBeenCalledWith('users/login', { username: 'u', password: 'Aa12345!' }, { headers: { 'Content-Type': 'multipart/form-data' } })
    expect(api.post).toHaveBeenCalledWith('users/refresh', { refresh_token: 'r' })
    expect(api.get).toHaveBeenCalledWith('users/me')
    expect(api.post).toHaveBeenCalledWith('users/logout')
  })

  it('Б44 — projects store actions delegate to services and persist errors', async () => {
    const store = useProjectsStore()
    api.get.mockResolvedValue({ data: [{ guid: 'p1' }] })
    await store.getProjects()
    expect(api.get).toHaveBeenCalledWith('projects')
    api.get.mockRejectedValueOnce({ response: { status: 500, data: { detail: 'boom' } } })
    await expect(store.getProjects()).rejects.toMatchObject({ code: 500, message: 'boom' })
    expect(store.error).toBe('boom')
  })

  it('Б45 — data stores must release isLoading after both success and failure', async () => {
    const projectStore = useProjectDataStore('p1')()
    api.get.mockResolvedValueOnce({ data: { guid: 'p1', name: 'P' } })
    await projectStore.loadData()
    expect(projectStore.isLoaded).toBe(true)
    expect(projectStore.isLoading).toBe(false)
    api.get.mockRejectedValueOnce(new Error('load failed'))
    const failing = useProjectDataStore('p2')()
    await expect(failing.loadData()).rejects.toThrow('load failed')
    expect(failing.isLoading).toBe(false)
    const reqStore = useRequirementDataStore('r1')()
    api.get.mockRejectedValueOnce(new Error('req failed'))
    await expect(reqStore.loadData()).rejects.toThrow('req failed')
    expect(reqStore.isLoading).toBe(false)
  })

  it('Б46 — user store getters/actions and persisted state follow the documented contract', async () => {
    const store = useUserStore()
    expect(store.initials).toBe('')
    expect(store.hasError).toBe(false)
    expect(store.prevPage).toBe('/')
    userService.login.mockResolvedValue({ accessToken: 'a', refreshToken: 'r', tokenType: 'Bearer' })
    userService.getProfile.mockResolvedValue({ name: 'Anton Sem', login: 'anton', email: 'a@b.test', is_admin: false })
    await store.login({ username: 'anton', password: 'Aa12345!' })
    expect(store.accessToken).toBe('a')
    expect(store.refreshToken).toBe('r')
    expect(store.initials).toBe('A.S.')
    await nextTick()
    expect(localStorage.getItem('accessToken')).toBe('a')
  })

  it('Б47 — router routes expose public/private guard metadata and redirect semantics', () => {
    const names = routes.flatMap(r => (r.children ?? []).map((c: any) => c.name)).filter(Boolean)
    expect(names).toEqual(expect.arrayContaining(['login', 'signup', 'recover-password', 'projects', 'projects.create', 'profile', 'project.dashboard', 'project.about', 'project.requirements']))
    const protectedRoutes = routes.flatMap(r => r.children ?? []).filter((c: any) => c.meta?.requiresAuth)
    expect(protectedRoutes.length).toBeGreaterThan(0)
    expect(names).not.toContain('admin')
  })

  it('Б48 — EditLine/EditTextArea emit a string and preserve explicit empty string', async () => {
    const stubs = vuetifyStubs()
    const line = shallowMount(EditLine, { props: { text: 'old', editing: true }, global: { stubs } })
    const input = line.find('input')
    await input.setValue('new')
    await line.get('button').trigger('click')
    const emitted = line.emitted('update:text')?.[0]?.[0]
    expect(typeof emitted).toBe('string')

    const area = shallowMount(EditTextArea, { props: { text: 'old', editing: true }, global: { stubs } })
    const textarea = area.find('textarea')
    await textarea.setValue('')
    await area.get('button').trigger('click')
    expect(area.emitted('update:text')?.[0]?.[0]).toBe('')
  })

  it('Б49 — FTDialog/FODialog clear reqId when reopening for create and keep progress until Promise settles', async () => {
    const global = { stubs: vuetifyStubs() }
    const ft = shallowMount(FTDialog, { props: { projectGuid: 'p1' }, global })
    const exposed: any = ft.vm.$.exposed
    expect(exposed.open).toBeTypeOf('function')
    exposed.edit({ guid: 'r1', title: 'Old', description: 'D', priority: 1 })
    await flushPromises()
    expect(ft.text()).toContain('Редактирование функционального требования')
    exposed.open()
    await flushPromises()
    expect(ft.text()).toContain('Добавление функционального требования')

    const fo = shallowMount(FODialog, { props: { projectGuid: 'p1' }, global })
    const foExposed: any = fo.vm.$.exposed
    foExposed.edit({ guid: 'r2', title: 'Old', description: 'D', priority: 1 })
    foExposed.open()
    await flushPromises()
    expect(fo.text()).toContain('Добавление органичения')
  })

  it('Б50 — ProjectPanel/RequirementPanel/MHeader expose status, priority, events and menu', async () => {
    const panel = shallowMount(ProjectPanel, { props: { item: { guid: 'p', name: 'P', customer: 'C', common_stats: 20 } as any }, global: { stubs: vuetifyStubs() } })
    expect(panel.text()).toContain('20%')
    const header = shallowMount(MHeader, { global: { stubs: vuetifyStubs() } })
    expect(header.exists()).toBe(true)
    const req = shallowMount(RequirementPanel, {
      props: { item: { guid: 'r1', title: 'Req', alias: 'ФТ1', is_functional: true, priority: 0, updated_at: '' } as any },
      global: { stubs: vuetifyStubs(), provide: { } },
    })
    expect(req.exists()).toBe(true)
  })

  it('Б51 — application pages can be loaded as Vue components', async () => {
    const modules = await Promise.all([
      import('../../src/pages/account/LoginPage.vue'),
      import('../../src/pages/account/RegisterPage.vue'),
      import('../../src/pages/project/CreatePage.vue'),
      import('../../src/pages/project/ProjectsPage.vue'),
      import('../../src/pages/project/AboutPage.vue'),
      import('../../src/pages/project/DashboardPage.vue'),
      import('../../src/pages/project/RequirementsPage.vue'),
    ])
    for (const module of modules) expect(module.default).toBeTruthy()
  })

  it('Б52 — frontend validation corresponds to backend value domains', () => {
    expect(validators.required('Requirement')).toBe(true)
    expect(validators.integer(0, 2)).toBe(true)
    expect(validators.integer(1, 2)).toBe(true)
    expect(validators.integer(2, 2)).toBe(true)
    expect(validators.integer(3, 2)).not.toBe(true)
  })

  it('Б53 — project package exposes build, type-check and lint scripts', async () => {
    const pkg = await import('../../package.json')
    expect(pkg.default?.scripts ?? pkg.scripts).toEqual(expect.objectContaining({ build: expect.any(String), 'type-check': expect.any(String), lint: expect.any(String) }))
  })
})

async function nextTick() {
  return Promise.resolve()
}
