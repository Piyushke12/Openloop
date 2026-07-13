import { Router } from 'express';
import { loopsController } from '../controllers/loops.controller';

const router = Router();

router.post('/', loopsController.createLoop);
router.get('/', loopsController.listLoops);
router.get('/:id', loopsController.getLoop);
router.get('/:id/stream', loopsController.streamLoop);
router.get('/:id/iterations/:n', loopsController.getIteration);
router.post('/:id/pause', loopsController.pauseLoop);
router.post('/:id/resume', loopsController.resumeLoop);
router.post('/:id/stop', loopsController.stopLoop);
router.post('/:id/rerun', loopsController.rerunLoop);
router.post('/:id/discuss', loopsController.discussLoop);

export default router;
