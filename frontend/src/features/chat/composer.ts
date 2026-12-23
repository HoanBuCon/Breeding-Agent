/** What both places where a person writes to the assistant say and accept. */
export const COMPOSER_NOTICE =
  "Tin nhắn dẫn tới ticket hoặc yêu cầu phê duyệt có thể được IT và người duyệt đọc. Đừng gửi mật khẩu trong chat.";
export const MESSAGE_MAX_CHARS = 4000;

/**
 * A first message typed outside the chat travels in router state, not in the address: it may hold
 * private detail, and a link from outside must not be able to send a message in someone's name.
 */
export interface FirstMessageState {
  firstMessage: string;
}
