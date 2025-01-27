import numpy as np
import random as rnd
import queue as q
from enum import Enum

class Gobang_Phase(Enum):
    IN_GAME = "IN GAME"
    IN_PUT = "IN PUT"
    END_GAME = "END GAME"

class Gobang_Player(Enum):
    PLAYER1 = 1
    PLAYER2 = 2

class Gobang_Mode(Enum):
    AUTO = "AUTO"
    MANUAL = "MANUAL"

class Gobang:
    def __init__(self):
        self.board = np.zeros((19, 19))
        self.turn_player = None
        self.game_mode = None
        self.game_phase = None
        self.win_serial = []
        self.dir_dict = {
            'up': lambda x, y: [[x-i for i in range(1, 5)], [y for _ in range(1, 5)]],
            'down': lambda x, y: [[x+i for i in range(1, 5)], [y for _ in range(1, 5)]],
            'left': lambda x, y: [[x for _ in range(1, 5)], [y-i for i in range(1, 5)]],
            'right': lambda x, y: [[x for _ in range(1, 5)], [y+i for i in range(1, 5)]],
            'up_left': lambda x, y: [[x-i for i in range(1, 5)], [y-i for i in range(1, 5)]],
            'up_right': lambda x, y: [[x-i for i in range(1, 5)], [y+i for i in range(1, 5)]],
            'down_left': lambda x, y: [[x+i for i in range(1, 5)], [y-i for i in range(1, 5)]],
            'down_right': lambda x, y: [[x+i for i in range(1, 5)], [y+i for i in range(1, 5)]]
        }

    def game_init(self):
        self.board = np.zeros((19, 19))
        self.turn_player = rnd.choice([Gobang_Player.PLAYER1, Gobang_Player.PLAYER2])
        self.game_mode = Gobang_Mode.MANUAL
        self.game_phase = q.Queue()
        self.win_serial = []

    def put_stone(self, x=0, y=0):
        if self.game_mode == Gobang_Mode.AUTO:
            x = rnd.randint(0, 18)
            y = rnd.randint(0, 18)
        try:
            if self.board[x, y] != 0:
                print('Position had been put')
            else:
                self.board[x, y] = self.turn_player.value
                self.game_phase.put(Gobang_Phase.IN_PUT)
                if self.win_check(x, y):
                    self.game_phase.put(Gobang_Phase.END_GAME)
                    print(self.win_serial)
                if self.turn_player == Gobang_Player.PLAYER1:
                    self.turn_player = Gobang_Player.PLAYER2 
                else:
                    self.turn_player = Gobang_Player.PLAYER1
            return x, y
        except Exception as e:
            print(e)
    
    def set_auto(self):
        self.game_mode = Gobang_Mode.AUTO
    
    def set_manual(self):
        self.game_mode = Gobang_Mode.MANUAL

    def get_stone(self, x, y):
        if x < 0 or x > 18 or y < 0 or y > 18:
            return 0
        else:   
            return self.board[x, y]
    
    def get_mode(self):
        return self.game_mode
    
    def get_board(self):
        return self.board

    def get_turn_player(self):
        return self.turn_player
    
    def get_status(self):
        if self.game_phase.empty():
            return Gobang_Phase.IN_GAME
        else:
            return self.game_phase.get() 
    
    def get_win_serial(self):
        return self.win_serial

    def win_check(self, x, y)->bool:
        up = self.dir_dict['up'](x, y)
        down = self.dir_dict['down'](x, y)
        left = self.dir_dict['left'](x, y)
        right = self.dir_dict['right'](x, y)
        up_left = self.dir_dict['up_left'](x, y)
        up_right = self.dir_dict['up_right'](x, y)
        down_left = self.dir_dict['down_left'](x, y)
        down_right = self.dir_dict['down_right'](x, y)

        orig_pos = [x, y]
        dir_packs = [[up, down], [left, right], [up_left, down_right], [up_right, down_left]]

        for dir_pack in dir_packs:
            count, serial = 1, [orig_pos]
            for n, dir in enumerate(dir_pack):
                for x, y in zip(*dir):
                    if self.turn_player.value == self.get_stone(x, y):
                        count += 1
                        if n == 0:
                            serial.append([x, y])
                        else:
                            serial.insert(0, [x, y])
                        if count == 5:
                            self.win_serial = serial
                            return True
                        else:
                            continue
                    else:
                        break
       
        return False
