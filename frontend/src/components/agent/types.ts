/**
 * Agent message + event types: mirrors backend SSE event shape.
 *
 * The backend agent runtime emits a stream of events; the frontend
 * accumulates them into Message objects. See docs/agent-runtime.md.
 */

export type Role = "user" | "assistant" | "tool";

export interface UserTurn {
  id: string;
  role: "user";
  text: string;
  attachments?: AgentMultimodalAttachment[];
  contextAttachments?: AgentContextAttachment[];
  createdAt: string;
}

export interface AssistantTurn {
  id: string;
  role: "assistant";
  text: string;            // accumulated as tokens stream
  toolCalls: ToolCall[];   // collapsed cards inline within the message
  status: "streaming" | "done" | "error";
  error?: string;
  createdAt: string;
}

export type Message = UserTurn | AssistantTurn;

export type AgentContextAttachmentKind = "job" | "clip" | "broll" | "brand";

export interface AgentContextAttachment {
  id: string;
  kind: AgentContextAttachmentKind;
  title: string;
  text: string;
  sourceId?: string | null;
}

export type AgentMultimodalAttachmentKind = "image" | "video" | "document";

export interface AgentMultimodalAttachment {
  id: string;
  kind: AgentMultimodalAttachmentKind;
  filename: string;
  mediaType: string;
  dataBase64?: string;
  url?: string;
  size?: number;
}

export interface ToolCall {
  id: string;
  name: string;            // e.g. "get_clip"
  argsJson: string;        // pretty-printed JSON
  resultJson?: string;     // pretty-printed JSON; undefined while in flight
  latencyMs?: number;
  costUsd?: number;
  status: "running" | "pending_approval" | "done" | "error";
  error?: string;
  approval?: {
    status: "pending" | "approved" | "denied";
    message?: string;
  };
}

// SSE events the frontend expects.

export type AgentEvent =
  | { type: "token"; text: string }
  | { type: "tool_call"; toolCall: ToolCall }
  | { type: "tool_result"; toolCallId: string; resultJson: string; latencyMs: number; costUsd?: number }
  | { type: "tool_error"; toolCallId: string; error: string }
  | { type: "deferred_tool_request"; approvals: ToolCall[]; calls: ToolCall[]; metadata?: Record<string, unknown> }
  | { type: "tokens_used"; in: number; out: number; costUsd: number }
  | { type: "done" }
  | { type: "error"; error: string };

// Session metadata.

export interface AgentSession {
  id: string;
  jobId: string | null;
  title: string;
  model: string;          // e.g. "gemini-2.5-flash-lite"
  provider: string;       // e.g. "gemini"
  tokensIn: number;
  tokensOut: number;
  costUsd: number;
  createdAt: string;
  updatedAt: string;
}
