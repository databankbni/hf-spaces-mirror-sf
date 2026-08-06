# Technical Manual — Bank Card Loss Reporting

## Features & Implementation

| Feature | Technology | Description |
|---------|-----------|-------------|
| Voice Interaction | Tencent Cloud ASR Web SDK | Press-to-talk → real-time recognition → LLM agent |
| Multi-Step Form | State Machine | Card number → ID number → Loss reason |
| Widget System | Vue Components | Picker, input, confirm widgets |
| LLM Intent Parsing | OpenAI SDK | Natural language → structured intent + extracted data |

## Architecture

```
┌─────────────┐   ┌──────────┐   ┌───────────┐   ┌──────────┐
│ ConfigDrawer│   │   ASR    │   │    LLM    │   │  State   │
│  Settings   │   │ Speech   │   │  Dialogue │   │ Machine  │
└─────────────┘   │Recognition│  │ Generation│   │ Workflow │
                  └──────────┘   └───────────┘   └────┬─────┘
                                                       │
                                               handleUserInput()
                                               Unified Input Handler
                                                       │
                                               SDK.speak()
                                               Avatar Speech
```

## State Machine

```ts
const STATES = {
  welcome: { inputMode: 'passthrough', nextState: 'ask_card_no' },
  ask_card_no: { inputMode: 'regex', regexPattern: /\d{16,19}/ },
  ask_id_no: { inputMode: 'regex', regexPattern: /\d{17}[\dXx]/ },
  ask_reason: { inputMode: 'llm', llmIntents: ['confirm', 'edit'] },
  confirm: { inputMode: 'none', widgetType: 'confirm' },
  done: { inputMode: 'none', widgetType: 'text' },
}
```

## SDK Initialization

```ts
const { initSDK, destroy, getSdk } = useSdkCore('#avatar-canvas', logger)
await initSDK({
  containerId: '#avatar-canvas',
  appId, appSecret, gatewayServer,
  proxyWidget: sdkStore.proxyWidget,
  config: { layout: defaultLayout(bg) },
})
```

## Widget System

```ts
// Custom widget events mapped to user input
function onWidgetSelect(item: PickerOption) {
  handleUserInput(item.value, 'widget', item.intent)
}
function onWidgetSubmit(value: string) {
  handleUserInput(value, 'widget')
}
```

## Environment Variables

```env
VITE_APP_ID=           # SDK App ID
VITE_APP_SECRET=       # SDK App Secret
VITE_LLM_API_KEY=      # LLM API Key
VITE_LLM_ENDPOINT=https://dashscope.aliyuncs.com/compatible-mode/v1
VITE_ASR_APP_ID=       # Tencent Cloud APPID
VITE_ASR_SECRET_ID=    # Tencent Cloud SecretId
VITE_ASR_SECRET_KEY=   # Tencent Cloud SecretKey
```
