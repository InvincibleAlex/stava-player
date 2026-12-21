from PyQt6.QtCore import QCoreApplication, QTimer


class NavigationController:
    def __init__(self, main_window):
        self.main = main_window
        self.anim_manager = main_window.anim_manager
        self._wave_fade = QTimer(main_window)
        self._wave_fade.setSingleShot(True)
        self._wave_fade.timeout.connect(self._fade_waveform_in_after_layout_transition)

    def _switch_page(self, index):
        stack = self.main.right_stack
        target = stack.widget(index - 1)
        if stack.isVisible():
            self.anim_manager.animate_stack_switch(stack, stack.currentWidget(), target)
        elif target:
            stack.setCurrentWidget(target)

    def on_tab_changed(self, index):
        # Reset Playlist Dashboard daca apasam din nou pe tab.
        if (
            index == 2
            and self.main.right_stack.isVisible()
            and self.main.right_stack.currentWidget() == self.main.ui_playlist
        ):
            self._switch_page(index)
            self.main.bg_manager.update_background()
            self.main.ui_playlist.go_to_dashboard(reset_history=True)
            return

        if index and self.main.ui_player.current_mode == "MINI" and self.main.right_stack.isVisible():
            self._switch_page(index)
            self.main.bg_manager.update_background()
            return

        if index == 0:
            self.anim_manager.cancel_stack_switch()

        if getattr(self.main, 'anim_group', None):
            self.anim_manager._stop_previous_animation()

        mode = "FULL" if index == 0 else "MINI"
        if self.main.ui_player.current_mode != mode:
            self.anim_manager.animate_player_artwork_resize(
                lambda: self._apply_layout(index, switching_player_size=True)
            )
        else:
            self._apply_layout(index, switching_player_size=False)

    def _apply_layout(self, index, switching_player_size):
        updates_suspended = False
        try:
            if switching_player_size:
                self._prepare_waveform_for_layout_transition()

            self.main.setUpdatesEnabled(False)
            updates_suspended = True

            self._clear_player_transition_effects()

            if index == 0:
                self.main.right_stack.hide()
                self.main.ui_player.setMinimumWidth(0)
                self.main.ui_player.setMaximumWidth(16777215)
                self.main.ui_player.set_mode_full()

                self.main.split_layout.setStretch(0, 1)
                self.main.split_layout.setStretch(1, 0)
            else:
                self.main.right_stack.show()

                self.main.ui_player.set_mode_mini(deferred_refresh=None)

                self.main.split_layout.setStretch(0, 1)
                self.main.split_layout.setStretch(1, 3)

                if switching_player_size:
                    total_w = self.main.content_area.width()
                    target_player_w = total_w // 4
                    self.main.ui_player.setFixedWidth(target_player_w)

                    art = self.main.ui_player.artwork_container
                    if art:
                        art_available_w = target_player_w - 30
                        art.setFixedHeight(art_available_w)

                    self.main.split_layout.activate()
                    if self.main.ui_player.content_widget and self.main.ui_player.content_widget.layout():
                        self.main.ui_player.content_widget.layout().activate()
                    QCoreApplication.sendPostedEvents(None, 0)

                    self.main.ui_player.setMinimumWidth(0)
                    self.main.ui_player.setMaximumWidth(16777215)
                    if art:
                        art.setMinimumHeight(0)
                        art.setMaximumHeight(16777215)

                self._switch_page(index)

            self.main.ui_player._force_layout_refresh()
            if self.main.ui_player.layout():
                self.main.ui_player.layout().activate()

            self.main.setUpdatesEnabled(True)
            updates_suspended = False
            self.main.update()
            self.main.bg_manager.update_background()
            if switching_player_size:
                self._wave_fade.start(120)

        except Exception as e:
            print(f"Nav Error: {e}")
            self._fade_waveform_in_after_layout_transition()
        finally:
            if updates_suspended:
                self.main.setUpdatesEnabled(True)

    def _clear_player_transition_effects(self):
        ui_player = getattr(self.main, "ui_player", None)
        if not ui_player:
            return

        # Oprim intai animatiile care tintesc aceste efecte. setGraphicsEffect(None)
        # sterge efectul, iar o animatie ramasa fara tinta lasa randarea efectelor
        # intr-o stare inconsistenta: apar pictori Qt imbricati si, dupa destule
        # tranzitii, aplicatia cade cu access violation.
        fade_group = getattr(ui_player, "_non_art_fade_group", None)
        if fade_group is not None:
            try:
                fade_group.stop()
            except Exception:
                pass

        widgets = [ui_player, getattr(ui_player, "lbl_art", None)]
        if hasattr(ui_player, "_non_art_transition_widgets"):
            widgets.extend(ui_player._non_art_transition_widgets())

        seen = set()
        for widget in widgets:
            if not widget or id(widget) in seen:
                continue
            seen.add(id(widget))
            try:
                widget.setGraphicsEffect(None)
            except Exception:
                pass

        waveform = getattr(ui_player, "waveform", None)
        is_loading = bool(getattr(getattr(self.main, "playback", None), "is_loading", False))
        waveform_transitioning = bool(getattr(waveform, "layout_transition_fade_active", False))
        if waveform and not is_loading and not waveform_transitioning:
            try:
                waveform.opacity_factor = 1.0
                waveform.update()
            except Exception:
                pass

    def _prepare_waveform_for_layout_transition(self):
        waveform = getattr(getattr(self.main, "ui_player", None), "waveform", None)
        if not waveform:
            return
        try:
            if hasattr(waveform, "prepare_for_layout_transition"):
                waveform.prepare_for_layout_transition()
            else:
                waveform.setUpdatesEnabled(False)
        except Exception:
            pass

    def _fade_waveform_in_after_layout_transition(self):
        waveform = getattr(getattr(self.main, "ui_player", None), "waveform", None)
        if not waveform:
            return
        try:
            if hasattr(waveform, "fade_in_after_layout_transition"):
                waveform.fade_in_after_layout_transition()
            else:
                waveform.setUpdatesEnabled(True)
                waveform.update()
        except Exception:
            pass
