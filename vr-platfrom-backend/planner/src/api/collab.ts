import type { CollabMessage, OutgoingCollabMessage } from '../types';

export interface CollabCallback {
  onOpen?: () => void;
  onClose?: (event: CloseEvent) => void;
  onMessage?: (message: CollabMessage) => void;
  onError?: (event: Event) => void;
}

class CollabClient {
  furnitureCheckpointSeconds = 5;
  private socket: WebSocket | null = null;
  private callbacks: CollabCallback = {};
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private desired: { token: string; roomId: string } | null = null;

  connect(token: string, roomId: string, callbacks: CollabCallback) {
    const changed = this.desired?.token !== token || this.desired.roomId !== roomId;
    this.callbacks = callbacks;
    this.desired = { token, roomId };
    if (changed) this.closeSocket();
    this.open();
  }

  private open() {
    if (!this.desired || this.socket?.readyState === WebSocket.OPEN || this.socket?.readyState === WebSocket.CONNECTING) return;
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    this.socket = new WebSocket(`${protocol}//${location.host}/ws`);
    const socket=this.socket;
    this.socket.onopen = () => {
      if(this.socket!==socket)return;
      if (!this.desired) return;
      this.send({
        type: 'join',
        token: this.desired.token,
        roomId: this.desired.roomId,
        clientType: 'web',
      });
      this.startPing();
      this.callbacks.onOpen?.();
    };
    this.socket.onmessage = (event) => {
      if(this.socket!==socket)return;
      try {
        const message = JSON.parse(event.data) as CollabMessage;
        if (message.type === 'welcome') this.furnitureCheckpointSeconds = Math.min(30, Math.max(1, message.checkpointSeconds || 5));
        this.callbacks.onMessage?.(message);
      } catch (error) {
        console.error('[Collab] Invalid message', error);
      }
    };
    this.socket.onerror = (event) => {if(this.socket===socket)this.callbacks.onError?.(event);};
    this.socket.onclose = (event) => {
      if(this.socket!==socket)return;
      this.socket = null;
      this.stopPing();
      this.callbacks.onClose?.(event);
      if (this.desired) this.scheduleReconnect();
    };
  }

  send(message: OutgoingCollabMessage) {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    }
  }

  disconnect() {
    this.desired = null;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = null;
    this.closeSocket();
  }

  private closeSocket() {
    this.stopPing();
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.close();
      this.socket = null;
    }
  }

  private startPing() {
    this.stopPing();
    this.pingTimer = setInterval(() => this.send({ type: 'ping' }), 10000);
  }

  private stopPing() {
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.pingTimer = null;
  }

  private scheduleReconnect() {
    if (this.reconnectTimer) return;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.open();
    }, 2000);
  }
}

export default new CollabClient();
