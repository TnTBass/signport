package tech.endorsed.signport.fabric.permission;

import me.lucko.fabric.api.permissions.v0.Permissions;
import net.fabricmc.fabric.api.permission.v1.PermissionContext;
import net.fabricmc.fabric.api.permission.v1.PermissionPredicates;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.server.permissions.PermissionLevel;
import net.minecraft.world.entity.player.Player;
import tech.endorsed.signport.permission.SignPortPermissions;

import java.util.function.Predicate;

public final class FabricSignPortPermissions implements SignPortPermissions.Provider {
    @Override
    public boolean check(CommandSourceStack source, String node, int opLevel) {
        return Permissions.check(source, node, PermissionLevel.byId(opLevel));
    }

    @Override
    public boolean check(CommandSourceStack source, String node, boolean fallback) {
        return Permissions.check(source, node, fallback);
    }

    @Override
    public boolean check(Player player, String node, int opLevel) {
        return Permissions.check(player, node, PermissionLevel.byId(opLevel));
    }

    @Override
    public boolean check(Player player, String node, boolean fallback) {
        return Permissions.check(player, node, fallback);
    }

    @Override
    public Predicate<CommandSourceStack> requireCommandPermission(String node, int opLevel) {
        return PermissionPredicates.custom(context -> {
            CommandSourceStack source = context.get(PermissionContext.COMMAND_SOURCE_STACK);
            if (source != null) {
                return check(source, node, opLevel);
            }
            if (context.get(PermissionContext.ENTITY) instanceof Player player) {
                return check(player, node, opLevel);
            }
            return context.permissionLevel().isEqualOrHigherThan(PermissionLevel.byId(opLevel));
        }, false);
    }
}
