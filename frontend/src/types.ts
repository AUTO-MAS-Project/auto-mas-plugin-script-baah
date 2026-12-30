export type Server =
  'CN' | 'CN_BILI' | 'JP' | 'GLOBAL' | 'GLOBAL_EN' | 'PC_STEAM' | 'PC_STEAM_EN' | 'PC_EXE_JP'
export interface Task {
  name: string
  enabled: boolean
}
export interface Raid {
  stage: number
  times: number
  enabled: boolean
}
export interface AreaRaid extends Raid {
  area: number
}
export interface Shop {
  enabled: boolean
  buy_all: boolean
  refresh_times: number
  rows: boolean[][]
}
export interface EditorConfig {
  server_type: Server
  lock_server_to_respond_y: boolean
  special_event_only: boolean
  exchange_event_only: boolean
  normal_event_only: boolean
  hard_event_only: boolean
  event_auto_story: boolean
  event_auto_quest: boolean
  event_auto_team: boolean
  event_raise_error: boolean
  one_click_only_event: boolean
  one_click_only_normal_triple: boolean
  one_click_only_hard_triple: boolean
  buy_ap_max_price: number
  buy_ap_add_times: number
  cafe_collect: boolean
  cafe_touch: boolean
  cafe_touch_way_diff: boolean
  cafe_camera_full: boolean
  cafe1_invite_seq: number
  cafe2_invite_seq: number
  cafe1_buy_invite_ticket: boolean
  cafe2_buy_invite_ticket: boolean
  cafe1_buy_invite_seq: number
  cafe2_buy_invite_seq: number
  cafe_invite_same_name_delay: boolean
  cafe_invite_same_name_delay_reverse: boolean
  smart_timetable: boolean
  timetable_weight_reward: number
  timetable_weight_heart: number
  timetable_weight_lock: number
  craft_times: number
  craft_use_quick: boolean
  contest_level_priority: number
  contest_rank_priority: number
  assault_level: number
  assault_auto_team: boolean
  assault_no_team_except: boolean
  grand_assault_left_level: number
  grand_assault_middle_level: number
  grand_assault_right_level: number
  grand_assault_no_fight: boolean
  grand_assault_no_team_except: boolean
  timetable_task: number[][]
  task_order_group: { pipelines: { tasks: Task[] }[]; active_index: number }
  wanted: AreaRaid[][]
  special: AreaRaid[][]
  exchange: AreaRaid[][]
  normal: AreaRaid[][]
  hard: AreaRaid[][]
  event: Raid[][]
  one_click_raid: Raid[][]
  shop_normal: Shop
  shop_contest: Shop
}
export interface Details {
  config: EditorConfig
  taskNames: string[]
  referencedAccounts: string[]
  ifManageConfig: boolean
  managedKeys: string[]
}
export interface Summary {
  name: string
  serverType: Server | null
  activePipelineIndex: number
  pipelineCount: number
  enabledTaskCount: number
  referencedAccounts: string[]
  parseError: string | null
}
export interface Catalog {
  configs: Summary[]
  ifManageConfig: boolean
  baahConfigured: boolean
}
