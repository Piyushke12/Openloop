import { Router } from 'express';
import { chatController } from '../controllers/chat.controller';

const router = Router();

// AI Chat endpoints - MUST come before /:chatId routes
router.post('/chat', chatController.chat);
router.post('/chat/stream', chatController.chatStream);

// Health check for streaming endpoint
router.get('/chat/stream', (req, res) => {
  res.json({ status: 'ok', message: 'Streaming endpoint is reachable' });
});

// Chat CRUD
router.post('/', chatController.createChat);
router.get('/', chatController.listChats);
router.get('/:chatId', chatController.getChat);
router.patch('/:chatId', chatController.updateChat);
router.delete('/:chatId', chatController.deleteChat);

// Messages
router.get('/:chatId/messages', chatController.getMessages);
router.post('/:chatId/messages', chatController.sendMessage);

export default router;
