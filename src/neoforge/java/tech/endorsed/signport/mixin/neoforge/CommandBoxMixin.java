package tech.endorsed.signport.mixin.neoforge;

import com.mojang.brigadier.tree.CommandNode;
import net.minecraft.commands.CommandBox;
import net.minecraft.server.permissions.PermissionSetSupplier;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import tech.endorsed.signport.neoforge.permission.NeoForgeCommandRequirement;

import java.util.function.Predicate;

@Mixin(CommandBox.class)
abstract class CommandBoxMixin {
    // NeoForge 26.4.1.0-beta does not yet recognize its own custom permission predicates.
    @Inject(method = "canNodeRun", at = @At("HEAD"), cancellable = true)
    private static void signport$checkRequirement(CommandNode<? extends PermissionSetSupplier> node,
            PermissionSetSupplier source, CallbackInfoReturnable<Boolean> cir) {
        if (node.getRequirement() instanceof NeoForgeCommandRequirement<?> requirement) {
            cir.setReturnValue(requirement.permits(source));
        }
    }

    @Inject(method = "convertNodePermissionCheck", at = @At("HEAD"), cancellable = true)
    private static void signport$convertRequirement(Predicate<? extends PermissionSetSupplier> predicate,
            CallbackInfoReturnable<Predicate<PermissionSetSupplier>> cir) {
        if (predicate instanceof NeoForgeCommandRequirement<?> requirement) {
            cir.setReturnValue(requirement.cast());
        }
    }
}
