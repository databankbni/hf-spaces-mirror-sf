/** ASR 识别结果 */
export interface AsrResult {
  text: string
  isFinal: boolean
  timestamp: number
}

/** ASR 状态 */
export type AsrStatus = 'idle' | 'listening' | 'processing' | 'error'

/** ASR 服务配置 */
export interface AsrConfig {
  apiKey?: string
  apiSecret?: string
  endpoint?: string
  language?: string
  [key: string]: unknown
}

/** ASR 服务事件回调 */
export interface AsrCallbacks {
  onResult: (result: AsrResult) => void
  onStatusChange: (status: AsrStatus) => void
  onError: (error: Error) => void
}

/** ASR 服务抽象接口 */
export interface AsrService {
  /** Init ASR 服务 */
  init(config: AsrConfig, callbacks: AsrCallbacks): Promise<void>

  /** 开始Speech Recognition */
  start(): Promise<void>

  /** 停止Speech Recognition */
  stop(): Promise<void>

  /** 获取当前状态 */
  getStatus(): AsrStatus

  /** Destroy ASR 实例 */
  destroy(): void
}
