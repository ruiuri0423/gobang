import pygame
from pygame.locals import *
from Gobang import Gobang, Gobang_Phase, Gobang_Player, Gobang_Mode

class GobangUI:
    def __init__(self):
        self._running = True
        self._display_surf = None
        self._display_font = None
        self.size = self.column, self.row = 380, 380
        self.gobang = Gobang()
        self.game_phase = None
        self.game_mode = None
        self.game_board = None
        self.turn_player = None
        self.win_serial = None
        self.put_x = None
        self.put_y = None

    def on_init(self):
        pygame.init()
        self.gobang.game_init()
        self.game_phase = self.gobang.get_status()
        self.game_mode = self.gobang.get_mode()
        self.game_board = self.gobang.get_board()
        self.turn_player = self.gobang.get_turn_player()
        self._display_font = pygame.font.Font(None, 50)
        self._display_surf = pygame.display.set_mode(self.size, pygame.HWSURFACE | pygame.DOUBLEBUF)
        for i in range(0, 19):
            pygame.draw.line(self._display_surf, (255, 255, 255), (10+(20*i), 10), (10+(20*i), self.row-10))
            pygame.draw.line(self._display_surf, (255, 255, 255), (10, 10+(20*i)), (self.column-10, 10+(20*i)))
        pygame.display.update()
        self._running = True
 
    def on_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and self.game_phase == Gobang_Phase.END_GAME:
            self.on_init()
        elif self.game_mode == Gobang_Mode.AUTO and self.game_phase == Gobang_Phase.IN_GAME:
            self.put_y, self.put_x = self.gobang.put_stone()
        elif event.type == pygame.MOUSEBUTTONDOWN and self.game_phase == Gobang_Phase.IN_GAME:
            if self.game_mode == Gobang_Mode.MANUAL:
                buttons = pygame.mouse.get_pressed()
                if buttons[0]:
                    position = pygame.mouse.get_pos()
                    x = round(position[0])//20
                    y = round(position[1])//20
                    self.gobang.put_stone(y, x)
                    self.put_y, self.put_x = y, x
                elif buttons[2]:
                    self.gobang.set_auto()
        elif event.type == pygame.QUIT:
            self._running = False

    def on_loop(self):
        self.game_mode = self.gobang.get_mode()
        self.game_board = self.gobang.get_board()
        self.turn_player = self.gobang.get_turn_player()
        self.win_serial = self.gobang.get_win_serial()

        if self.game_phase != Gobang_Phase.END_GAME:
            self.game_phase = self.gobang.get_status()
        
    def on_render(self):
        if self.game_phase == Gobang_Phase.IN_PUT:
            geometry = lambda pos : 10 + 20 * pos
            print(f'place position: {self.put_x}, {self.put_y}, Player is {self.turn_player}')
            if self.turn_player == Gobang_Player.PLAYER1:
                pygame.draw.circle(self._display_surf, (0, 0, 255), (geometry(self.put_x), geometry(self.put_y)), 8)
            elif self.turn_player == Gobang_Player.PLAYER2:
                pygame.draw.circle(self._display_surf, (0, 255, 0), (geometry(self.put_x), geometry(self.put_y)), 8)
        elif self.game_phase == Gobang_Phase.END_GAME:
            geometry = lambda pos : 10 + 20 * pos
            pygame.draw.line(self._display_surf, (200, 180, 255), 
                             (geometry(self.win_serial[ 0][1]), geometry(self.win_serial[ 0][0])), 
                             (geometry(self.win_serial[-1][1]), geometry(self.win_serial[-1][0])), width=5)
            text = self._display_font.render(f'Player {self.turn_player.value} win!', True, (255, 128, 128))
            text_rect = text.get_rect(center=(self.column//2, self.row//2)) # given position
            self._display_surf.blit(text, text_rect)

        pygame.display.update()

    def on_cleanup(self):
        pygame.quit()
 
    def on_execute(self):
        if self.on_init() == False:
            self._running = False
 
        while( self._running ):
            events = pygame.event.get()
            for event in events:
                self.on_event(event)
            self.on_loop()
            self.on_render()
        self.on_cleanup()
 
if __name__ == "__main__" :
    theApp = GobangUI()
    theApp.on_execute()
