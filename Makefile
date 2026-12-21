CFLAGS ?= -O2

9vm-kodachi.so: src/agreement.c include/terminal9-native-plugin.h
	$(CC) $(CFLAGS) -Wall -Wextra -Werror -Iinclude -fPIC -shared -o $@ $< $(shell pkg-config --cflags --libs gtk+-3.0 gmodule-2.0)

.PHONY: install test clean
install: 9vm-kodachi.so
	/usr/bin/python3 -I 9vm-kodachi.py install

test: 9vm-kodachi.so
	/usr/bin/python3 -m unittest discover -s tests
	@if test -f /usr/share/terminal9/terminal9-plugins.bash; then bash tests/plugin-install.sh; fi

clean:
	rm -f 9vm-kodachi.so
