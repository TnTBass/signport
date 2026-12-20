package tech.endorsed.signport.neoforge.permission;

import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.ParseContext;
import net.minecraft.commands.ServerPlayerSuggestionContext;
import net.minecraft.commands.arguments.ValidationWrapper;
import net.minecraft.core.Holder;
import net.minecraft.core.HolderGetter;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.permissions.Permission;
import net.minecraft.server.permissions.PermissionLevel;
import net.minecraft.server.permissions.PermissionSet;
import net.minecraft.server.permissions.PermissionSetSupplier;
import net.minecraft.util.context.ContextKeySet;
import net.minecraft.world.flag.FeatureFlagSet;
import net.minecraft.world.level.storage.loot.Validatable;

import java.util.function.Predicate;

public record NeoForgeCommandRequirement<T extends PermissionSetSupplier>(NeoForgeSignPortPermissions permissions,
        String node, int opLevel) implements Predicate<T> {

    @Override
    public boolean test(T source) {
        return permits(source);
    }

    public boolean permits(PermissionSetSupplier source) {
        return switch (source) {
            case CommandSourceStack stack -> permissions.check(stack, node, opLevel);
            case Context context -> permissions.check(context.source(), node, opLevel);
            case ServerPlayerSuggestionContext context -> permissions.check((ServerPlayer) context.entity(), node, opLevel);
            default -> source.permissions().hasPermission(new Permission.HasCommandLevel(PermissionLevel.byId(opLevel)));
        };
    }

    @SuppressWarnings("unchecked")
    public <S extends PermissionSetSupplier> NeoForgeCommandRequirement<S> cast() {
        return (NeoForgeCommandRequirement<S>) this;
    }

    // Parsing normally keeps only the vanilla permission set. Retain the source for permission providers.
    public record Context(ParseContext original, CommandSourceStack source) implements ParseContext {
        @Override
        public PermissionSet permissions() {
            return original.permissions();
        }

        @Override
        public HolderGetter.Provider holderGetters() {
            return original.holderGetters();
        }

        @Override
        public FeatureFlagSet enabledFeatures() {
            return original.enabledFeatures();
        }

        @Override
        public <V extends Validatable> ValidationWrapper<V> getOrCreateValidationWrapper(Holder<V> value,
                ContextKeySet keys) throws CommandSyntaxException {
            return original.getOrCreateValidationWrapper(value, keys);
        }
    }
}
