#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#define MAX_PLAYERS 4
#define MAX_NAME_LEN 32
#define ROLE_COUNT 22
#define MENU_ITEMS 3

enum InputKey {
    KEY_NONE,
    KEY_UP,
    KEY_DOWN,
    KEY_ENTER
};

const char *roles[] = {
    "Butcher",
    "Marksman",
    "Caveman",
    "Ronin",
    "Pirate",
    "Filcher",
    "Monk",
    "Executioner",
    "Gondolier",
    "Landsknecht",
    "Barbarian",
    "Chef Crispin",
    "Mountaineer",
    "Inquisitor",
    "Swashbuckler",
    "Peasant",
    "Valkyrie",
    "Shinobi",
    "Pestilence",
    "Sword and Board",
    "Druid",
    "Grand Vizier",
    "Apprentice",
    "Door"
};

static const char *menu_labels[MENU_ITEMS] = {
    "reroll",
    "reset",
    "exit"
};

typedef struct {
    int players;
    char names[MAX_PLAYERS][MAX_NAME_LEN];
    const char *assigned[MAX_PLAYERS];
    int has_roles;
    int selected_menu;
    int should_exit;
} AppState;

typedef struct {
    struct termios original;
    int active;
} TerminalState;

static void disable_raw_mode(TerminalState *terminal) {
    if (terminal->active) {
        tcsetattr(STDIN_FILENO, TCSAFLUSH, &terminal->original);
        terminal->active = 0;
    }
}

static int enable_raw_mode(TerminalState *terminal) {
    struct termios raw;

    if (tcgetattr(STDIN_FILENO, &terminal->original) == -1) {
        return 0;
    }

    raw = terminal->original;
    raw.c_lflag &= (tcflag_t)~(ECHO | ICANON);
    raw.c_iflag &= (tcflag_t)~(IXON | ICRNL);
    raw.c_cc[VMIN] = 1;
    raw.c_cc[VTIME] = 0;

    if (tcsetattr(STDIN_FILENO, TCSAFLUSH, &raw) == -1) {
        return 0;
    }

    terminal->active = 1;
    return 1;
}

static void clear_screen(void) {
    printf("\033[2J\033[H");
}

static void move_cursor_home(void) {
    printf("\033[H");
}

static void shuffle_copy(const char *src[], const char *dst[], int n) {
    for (int i = 0; i < n; i++) {
        dst[i] = src[i];
    }

    for (int i = n - 1; i > 0; i--) {
        int j = rand() % (i + 1);
        const char *tmp = dst[i];
        dst[i] = dst[j];
        dst[j] = tmp;
    }
}

static void trim_whitespace(char *text) {
    int start = 0;
    int end = (int)strlen(text);

    while (text[start] != '\0' && isspace((unsigned char)text[start])) {
        start++;
    }

    while (end > start && isspace((unsigned char)text[end - 1])) {
        end--;
    }

    if (start > 0) {
        memmove(text, text + start, (size_t)(end - start));
    }

    text[end - start] = '\0';
}

static enum InputKey read_menu_key(void) {
    unsigned char first;

    if (read(STDIN_FILENO, &first, 1) != 1) {
        return KEY_NONE;
    }

    if (first == '\r' || first == '\n') {
        return KEY_ENTER;
    }

    if (first == '\033') {
        unsigned char seq[2];

        if (read(STDIN_FILENO, &seq[0], 1) != 1) {
            return KEY_NONE;
        }

        if (read(STDIN_FILENO, &seq[1], 1) != 1) {
            return KEY_NONE;
        }

        if (seq[0] == '[' && seq[1] == 'A') {
            return KEY_UP;
        }

        if (seq[0] == '[' && seq[1] == 'B') {
            return KEY_DOWN;
        }
    }

    return KEY_NONE;
}

static int read_line(char *buffer, int size) {
    if (fgets(buffer, size, stdin) == NULL) {
        return 0;
    }

    if (strchr(buffer, '\n') != NULL) {
        buffer[strcspn(buffer, "\n")] = '\0';
    } else {
        int ch;
        while ((ch = getchar()) != '\n' && ch != EOF) {
        }
    }

    return 1;
}

static int prompt_player_count(void) {
    char input[16];
    int count = 0;

    while (count < 1 || count > MAX_PLAYERS) {
        clear_screen();
        printf("----------------------------\n\n");
        printf("number of players ? (1-%d): ", MAX_PLAYERS);
        fflush(stdout);

        if (!read_line(input, (int)sizeof(input))) {
            continue;
        }

        count = atoi(input);

        if (count < 1 || count > MAX_PLAYERS) {
            printf("choose max %d", MAX_PLAYERS);
            fflush(stdout);
            read_line(input, (int)sizeof(input));
        }
    }

    return count;
}

static void reset_players(AppState *app) {
    char input[MAX_NAME_LEN];

    app->players = prompt_player_count();

    for (int i = 0; i < app->players; i++) {
        do {
            clear_screen();
            printf("----------------------------\n\n");
            printf("name for player %d: ", i + 1);
            fflush(stdout);

            if (!read_line(input, MAX_NAME_LEN)) {
                input[0] = '\0';
            }

            trim_whitespace(input);

            if (input[0] == '\0') {

                fflush(stdout);
                read_line(input, MAX_NAME_LEN);
            }
        } while (input[0] == '\0');

        strncpy(app->names[i], input, MAX_NAME_LEN - 1);
        app->names[i][MAX_NAME_LEN - 1] = '\0';
        app->assigned[i] = NULL;
    }

    for (int i = app->players; i < MAX_PLAYERS; i++) {
        app->names[i][0] = '\0';
        app->assigned[i] = NULL;
    }

    app->has_roles = 0;
    app->selected_menu = 0;
}

static void reroll_roles(AppState *app) {
    const char *pool[ROLE_COUNT];

    shuffle_copy(roles, pool, ROLE_COUNT);

    for (int i = 0; i < app->players; i++) {
        app->assigned[i] = pool[i];
    }

    app->has_roles = 1;
}

static void draw_ui(const AppState *app) {
    move_cursor_home();
    printf("------------------------------------------------\n\n");

    for (int i = 0; i < app->players; i++) {
        const char *role = "[unassigned]";

        if (app->has_roles && app->assigned[i] != NULL) {
            role = app->assigned[i];
        }

        printf("\033[2K%d. %-20s -> %s\n", i + 1, app->names[i], role);
    }

    printf("--------------------\n");

    for (int i = 0; i < MENU_ITEMS; i++) {
        if (i == app->selected_menu) {
            printf("\033[2K\033[7m> %s\033[0m\n", menu_labels[i]);
        } else {
            printf("\033[2K  %s\n", menu_labels[i]);
        }
    }

    fflush(stdout);
}

static void handle_menu_input(AppState *app, enum InputKey key) {
    if (key == KEY_UP) {
        app->selected_menu = (app->selected_menu + MENU_ITEMS - 1) % MENU_ITEMS;
        return;
    }

    if (key == KEY_DOWN) {
        app->selected_menu = (app->selected_menu + 1) % MENU_ITEMS;
    }
}

static void handle_menu_action(AppState *app, TerminalState *terminal) {
    if (app->selected_menu == 0) {
        reroll_roles(app);
    } else if (app->selected_menu == 1) {
        disable_raw_mode(terminal);
        reset_players(app);
        enable_raw_mode(terminal);
        clear_screen();
    } else if (app->selected_menu == 2) {
        app->should_exit = 1;
    }
}

int main(void) {
    AppState app = {0};
    TerminalState terminal = {0};

    srand((unsigned int)time(NULL));

    reset_players(&app);

    if (!enable_raw_mode(&terminal)) {
        fprintf(stderr, "failed to configure terminal input\n");
        return 1;
    }

    clear_screen();

    while (!app.should_exit) {
        enum InputKey key;

        draw_ui(&app);
        key = read_menu_key();

        if (key == KEY_UP || key == KEY_DOWN) {
            handle_menu_input(&app, key);
        } else if (key == KEY_ENTER) {
            handle_menu_action(&app, &terminal);
        }
    }

    disable_raw_mode(&terminal);
    clear_screen();

    return 0;
}
