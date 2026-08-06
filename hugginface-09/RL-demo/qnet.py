import torch
import torch.nn as nn

try:
    from rl.rushhour_env import STATE_CHANNELS, ACTION_DIM, BOARD_SIZE
except ImportError:
    from rushhour_env import STATE_CHANNELS, ACTION_DIM, BOARD_SIZE


class QNet(nn.Module):
    def __init__(self, emb=64):
        super().__init__()
        self.state_tower = nn.Sequential(
            nn.Conv2d(STATE_CHANNELS, 32, 3, padding=1), nn.ReLU(),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(),
            nn.Flatten(),
            nn.Linear(64 * BOARD_SIZE * BOARD_SIZE, emb), nn.ReLU(),
        )
        self.action_tower = nn.Sequential(
            nn.Linear(ACTION_DIM, emb), nn.ReLU(),
            nn.Linear(emb, emb), nn.ReLU(),
        )
        self.head = nn.Sequential(
            nn.Linear(2 * emb, emb), nn.ReLU(),
            nn.Linear(emb, 1),
        )

    def forward(self, state, action):
        s = self.state_tower(state)
        a = self.action_tower(action)
        return self.head(torch.cat([s, a], dim=1)).squeeze(-1)

    @torch.no_grad()
    def score_moves(self, state_enc, action_feats, device='cpu'):
        self.eval()
        n = action_feats.shape[0]
        s = torch.as_tensor(state_enc, dtype=torch.float32, device=device)
        s = s.unsqueeze(0).expand(n, -1, -1, -1)
        a = torch.as_tensor(action_feats, dtype=torch.float32, device=device)
        return self.forward(s, a)
