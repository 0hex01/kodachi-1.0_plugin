#include "terminal9-native-plugin.h"
#include <stdio.h>

static gboolean at_end(GtkAdjustment *adjustment)
{
    double page = gtk_adjustment_get_page_size(adjustment);
    double end = gtk_adjustment_get_upper(adjustment);
    return page > 0 && end > 0 && gtk_adjustment_get_value(adjustment) + page >= end - 0.5;
}

static void update_agree(GtkAdjustment *adjustment, GtkWidget *button)
{
    if (gtk_widget_get_sensitive(button) || !gtk_widget_get_mapped(button) ||
        !at_end(adjustment))
        return;

    GtkLabel *hint = g_object_get_data(G_OBJECT(button), "agreement-hint");
    gtk_label_set_text(hint, "End reached. Click Agree or press Alt+A to accept.");
    gtk_widget_set_tooltip_text(button, "Accept the agreement (Alt+A)");
    gtk_style_context_add_class(gtk_widget_get_style_context(button),
                                GTK_STYLE_CLASS_SUGGESTED_ACTION);
    gtk_widget_set_sensitive(button, TRUE);
}

/* Terminal9 forks its window process. The invoking pane keeps the read end
 * of stdout and starts QEMU only after an explicit Agree response. */
static void respond(GtkButton *button, gpointer window)
{
    if (g_object_get_data(G_OBJECT(button), "agreement-hint")) {
        if (!gtk_widget_is_sensitive(GTK_WIDGET(button)))
            return;
        puts("9vm-kodachi:agree");
        fflush(stdout);
    }
    gtk_window_close(GTK_WINDOW(window));
}

static GtkWidget *agreement(const Terminal9NativeHostV1 *host, GtkWidget *window,
                            const gchar *target, gboolean private_mode,
                            gpointer *instance, GError **error)
{
    (void)private_mode;
    (void)instance;
    g_autofree gchar *text = NULL;
    if (!target || !g_file_get_contents(target, &text, NULL, error))
        return NULL;

    host->set_window_title(window, "Kodachi OS — Terminal9 Plugin Integration Agreement");
    gtk_window_set_default_size(GTK_WINDOW(window), 820, 660);
    GtkWidget *box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 12);
    gtk_container_set_border_width(GTK_CONTAINER(box), 16);
    GtkWidget *scroll = gtk_scrolled_window_new(NULL, NULL);
    GtkWidget *view = gtk_text_view_new();
    gtk_text_view_set_editable(GTK_TEXT_VIEW(view), FALSE);
    gtk_text_view_set_cursor_visible(GTK_TEXT_VIEW(view), FALSE);
    gtk_text_view_set_wrap_mode(GTK_TEXT_VIEW(view), GTK_WRAP_WORD_CHAR);
    gtk_text_view_set_left_margin(GTK_TEXT_VIEW(view), 14);
    gtk_text_view_set_right_margin(GTK_TEXT_VIEW(view), 14);
    gtk_text_buffer_set_text(gtk_text_view_get_buffer(GTK_TEXT_VIEW(view)), text, -1);
    gtk_container_add(GTK_CONTAINER(scroll), view);
    gtk_box_pack_start(GTK_BOX(box), scroll, TRUE, TRUE, 0);

    GtkWidget *buttons = gtk_button_box_new(GTK_ORIENTATION_HORIZONTAL);
    gtk_button_box_set_layout(GTK_BUTTON_BOX(buttons), GTK_BUTTONBOX_END);
    gtk_box_set_spacing(GTK_BOX(buttons), 10);
    GtkWidget *decline = gtk_button_new_with_label("Disagree");
    GtkWidget *accept = gtk_button_new_with_mnemonic("_Agree");
    GtkWidget *hint = gtk_label_new("Scroll to the end of the agreement to enable Agree.");
    GtkAdjustment *adjustment = gtk_scrolled_window_get_vadjustment(GTK_SCROLLED_WINDOW(scroll));
    gtk_widget_set_sensitive(accept, FALSE);
    gtk_widget_set_tooltip_text(accept, "Scroll to the bottom to agree");
    g_object_set_data(G_OBJECT(accept), "agreement-hint", hint);
    g_signal_connect_object(adjustment, "changed", G_CALLBACK(update_agree), accept, 0);
    g_signal_connect_object(adjustment, "value-changed", G_CALLBACK(update_agree), accept, 0);
    g_signal_connect(decline, "clicked", G_CALLBACK(respond), window);
    g_signal_connect(accept, "clicked", G_CALLBACK(respond), window);
    gtk_container_add(GTK_CONTAINER(buttons), decline);
    gtk_container_add(GTK_CONTAINER(buttons), accept);
    gtk_box_pack_end(GTK_BOX(box), buttons, FALSE, FALSE, 0);
    gtk_box_pack_start(GTK_BOX(box), hint, FALSE, FALSE, 0);
    puts("9vm-kodachi:ready");
    fflush(stdout);
    return box;
}

G_MODULE_EXPORT const Terminal9NativePluginV1 *
terminal9_native_plugin_init_v1(const Terminal9NativeHostV1 *host)
{
    static const Terminal9NativePluginV1 plugin = {
        TERMINAL9_NATIVE_PLUGIN_ABI_VERSION, sizeof(Terminal9NativePluginV1),
        "9vm-kodachi", "Kodachi VM 1.0", agreement, NULL
    };
    if (!host || host->abi_version != TERMINAL9_NATIVE_PLUGIN_ABI_VERSION)
        return NULL;
    return &plugin;
}
